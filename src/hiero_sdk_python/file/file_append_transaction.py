"""
Represents a file append transaction on the network.

This transaction appends data to an existing file on the network. If a file has multiple keys,
all keys must sign to modify its contents.

The transaction supports chunking for large files, automatically breaking content into
smaller chunks if the content exceeds the chunk size limit.

Inherits from the base ChunkedTransaction class and implements the required methods
to build and execute a file append transaction.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from hiero_sdk_python.file.file_id import FileId
from hiero_sdk_python.hapi.services import file_append_pb2
from hiero_sdk_python.hapi.services.schedulable_transaction_body_pb2 import SchedulableTransactionBody
from hiero_sdk_python.hbar import Hbar
from hiero_sdk_python.schedule.schedule_create_transaction import ScheduleCreateTransaction
from hiero_sdk_python.transaction.chunked_transaction import ChunkedTransaction
from hiero_sdk_python.utils.file_utils import encode_file_contents


if TYPE_CHECKING:
    from hiero_sdk_python.channels import _Channel
    from hiero_sdk_python.executable import _Method


class FileAppendTransaction(ChunkedTransaction):
    """
    Represents a file append transaction on the network.

    This transaction appends data to an existing file on the network. If a file has multiple keys,
    all keys must sign to modify its contents.

    The transaction supports chunking for large files, automatically breaking content into
    smaller chunks if the content exceeds the chunk size limit.

    Inherits from the base ChunkedTransaction class and implements the required methods
    to build and execute a file append transaction.
    """

    def __init__(
        self,
        file_id: FileId | None = None,
        contents: str | bytes | None = None,
        max_chunks: int | None = None,
        chunk_size: int | None = None,
    ):
        super().__init__()
        self.file_id: FileId | None = file_id
        self.contents: bytes | None = encode_file_contents(contents)
        self.max_chunks: int = 20
        self.chunk_size: int = 4096
        self._default_transaction_fee = Hbar(5).to_tinybars()

        if max_chunks is not None:
            self.set_max_chunks(max_chunks)
        if chunk_size is not None:
            self.set_chunk_size(chunk_size)

        self._total_chunks = self._calculate_total_chunks()

    def _calculate_total_chunks(self) -> int:
        """
        Calculate payload chunks, treating empty contents as one chunk.

        Returns:
            int: The total number of chunks needed.
        """
        if not self.contents:
            return 1
        return math.ceil(len(self.contents) / self.chunk_size)

    def get_required_chunks(self) -> int:
        """
        Calculate the chunks required for the current contents and chunk size.

        Returns:
            int: The number of chunks required.
        """
        return self._calculate_total_chunks()

    def set_file_id(self, file_id: FileId) -> FileAppendTransaction:
        """
        Sets the file ID for this file append transaction.

        Args:
            file_id (FileId): The file ID to append to.

        Returns:
            FileAppendTransaction: This transaction instance.
        """
        self._require_not_frozen()
        self.file_id = file_id
        return self

    def set_contents(self, contents: str | bytes | bytearray | None) -> FileAppendTransaction:
        """
        Sets the contents for this file append transaction.

        Args:
            contents (str | bytes | bytearray | None): The contents to append to the file.
                Strings will be automatically encoded as UTF-8 bytes.

        Returns:
            FileAppendTransaction: This transaction instance.
        """
        self._require_not_frozen()
        self.contents = encode_file_contents(contents)
        self._total_chunks = self._calculate_total_chunks()
        return self

    def _build_proto_body(self) -> file_append_pb2.FileAppendTransactionBody:
        """
        Returns the protobuf body for the file append transaction.

        Returns:
            FileAppendTransactionBody: The protobuf body for this transaction.

        Raises:
            ValueError: If file_id is not set.
        """
        # Calculate the current chunk's content
        if self.file_id is None:
            raise ValueError("Missing required FileID")

        contents = self.contents if self.contents is not None else b""

        if self._current_chunk_index is not None:
            chunk_contents = self._current_chunk_slice(contents)
            return file_append_pb2.FileAppendTransactionBody(
                fileID=self.file_id._to_proto() if self.file_id else None, contents=chunk_contents
            )

        return file_append_pb2.FileAppendTransactionBody(
            fileID=self.file_id._to_proto() if self.file_id else None, contents=contents
        )

    def build_transaction_body(self) -> Any:
        """
        Builds the transaction body for this file append transaction.

        Returns:
            TransactionBody: The built transaction body.
        """
        file_append_body = self._build_proto_body()
        transaction_body = self.build_base_transaction_body()
        transaction_body.fileAppend.CopyFrom(file_append_body)
        return transaction_body

    def _require_single_chunk(self) -> None:
        """
        Ensure this file append fits in one chunk.

        Raises:
            RuntimeError: If more than one chunk is required.
        """
        # A restored transaction holds only the first chunk in `contents` and the
        # default `chunk_size`, so count its prepared bodies (one per transaction ID).
        required_chunks = (
            len(self._transaction_body_bytes) if self._transaction_body_bytes else self.get_required_chunks()
        )

        if required_chunks > 1:
            raise RuntimeError(
                f"Cannot schedule FileAppendTransaction because the contents exceeds "
                f"the maximum chunk size of {self.chunk_size} bytes"
            )

    def schedule(self) -> ScheduleCreateTransaction:
        """
        Converts this transaction into a scheduled transaction.
        """
        self._require_single_chunk()
        return super().schedule()

    def build_scheduled_body(self) -> SchedulableTransactionBody:
        """
        Builds the scheduled transaction body for this file append transaction.

        Returns:
            SchedulableTransactionBody: The built scheduled transaction body.

        Raises:
            RuntimeError: If more than one chunk is required.
        """
        self._require_single_chunk()
        file_append_body = self._build_proto_body()
        schedulable_body = self.build_base_scheduled_body()
        schedulable_body.fileAppend.CopyFrom(file_append_body)
        return schedulable_body

    def _get_method(self, channel: _Channel) -> _Method:
        """
        Gets the method to execute the file append transaction.

        This internal method returns a _Method object containing the appropriate gRPC
        function to call when executing this transaction on the Hedera network.

        Args:
            channel (_Channel): The channel containing service stubs

        Returns:
            _Method: An object containing the transaction function to append to a file.
        """
        from hiero_sdk_python.executable import _Method

        return _Method(transaction_func=channel.file.appendContent, query_func=None)

    def _from_proto(self, proto: file_append_pb2.FileAppendTransactionBody) -> FileAppendTransaction:
        """
        Restore file append fields from a protobuf body.

        Args:
            proto: The protobuf object to initialize from.

        Returns:
            FileAppendTransaction: This transaction instance.
        """
        self.file_id = FileId._from_proto(proto.fileID) if proto.HasField("fileID") else None
        self.contents = proto.contents
        self._total_chunks = self._calculate_total_chunks()
        return self

    @classmethod
    def _from_protobuf(cls, transaction_body):
        transaction = super()._from_protobuf(transaction_body)
        if transaction_body.HasField("fileAppend"):
            transaction._from_proto(transaction_body.fileAppend)
        return transaction
