"""
Mirror Node Account Balance Query.

Gets the HBAR balance of an account from the mirror node REST API.

This is the replacement for CryptoGetAccountBalanceQuery, which relies on
the consensus node CryptoService/cryptoGetBalance endpoint.

Only the HBAR balance is returned. Token balances are not covered by this
query.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from hiero_sdk_python import ContractId
from hiero_sdk_python.account.account_id import AccountId
from hiero_sdk_python.account.account_mirror_node_balance import (
    MirrorNodeAccountBalance,
)
from hiero_sdk_python.client.client import Client
from hiero_sdk_python.exceptions import PrecheckError
from hiero_sdk_python.query._mirror_node_rest import to_account_id_param
from hiero_sdk_python.query.query import Query
from hiero_sdk_python.response_code import ResponseCode


LOGGER = logging.getLogger(__name__)


class MirrorNodeAccountBalanceQuery:
    """
    Get the HBAR balance of an account from the mirror node REST API.

    The account may be identified by:
    - shard.realm.num
    - an EVM address
    - a public key alias

    Only the HBAR balance is returned.
    """

    def __init__(
        self,
        account_id: AccountId | None = None,
        contract_id: ContractId | None = None,
    ) -> None:
        if account_id is not None and not isinstance(account_id, AccountId):
            raise TypeError("account_id must be an AccountId.")

        if contract_id is not None and not isinstance(contract_id, ContractId):
            raise TypeError("contract_id must be a ContractId.")

        self._account_id: AccountId | None = account_id
        self._contract_id: ContractId | None = contract_id

        # Contract ID takes precedence when both are provided.
        if contract_id is not None:
            self._account_id = None

        self._max_attempts: int = 10
        self._max_backoff: float = 8.0

    @property
    def account_id(self) -> AccountId:
        """
        Return the account ID.

        Returns:
            The account ID.
        """
        return self._account_id

    def set_account_id(self, account_id: AccountId) -> MirrorNodeAccountBalanceQuery:
        """
        Set the account ID for which the balance is requested.

        Args:
            account_id (AccountId): The account ID.

        Returns:
            This query instance.
        Raises:
            ValueError: If account_id is None.
            TypeError: If account_id is not of type AccountId
        """
        if account_id is None:
            raise ValueError("account_id must not be None")

        if not isinstance(account_id, AccountId):
            raise TypeError("account_id must be an AccountId.")

        self._account_id = account_id
        return self

    @property
    def max_attempts(self) -> int:
        """
        Return the maximum number of HTTP attempts.

        Returns:
            Maximum number of attempts.
        """
        return self._max_attempts

    def set_max_attempts(
        self,
        max_attempts: int,
    ) -> MirrorNodeAccountBalanceQuery:
        """
        Set the maximum number of HTTP attempts.

        Args:
            max_attempts (int): Maximum number of attempts.

        Returns:
            This query instance.

        Raises:
            TypeError: If max_attempts is not an int
            ValueError: If max_attempts is not greater than zero.
        """

        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int):
            raise TypeError("max_attempts must be an integer")

        if max_attempts <= 0:
            raise ValueError("max_attempts must be greater than zero")

        self._max_attempts = max_attempts
        return self

    @property
    def max_backoff(self) -> float:
        """
        Return the maximum retry backoff in seconds.

        Returns:
            Maximum backoff duration in seconds.
        """
        return self._max_backoff

    def set_max_backoff(
        self,
        max_backoff: float,
    ) -> MirrorNodeAccountBalanceQuery:
        """
        Set the maximum retry backoff in seconds.

        Args:
            max_backoff (int|float): Maximum backoff duration in seconds.

        Returns:
            This query instance.

        Raises:
            TypeError: If max_backoff is not a int ot float.
            ValueError: If max_backoff is less than 0.5 seconds.
        """
        if isinstance(max_backoff, bool) or not isinstance(max_backoff, (int, float)):
            raise TypeError("max_backoff must be a number")

        if max_backoff < 0.5:
            raise ValueError("max_backoff must be at least 0.5 seconds")

        self._max_backoff = max_backoff
        return self

    @staticmethod
    def _should_retry_status(status_code: int) -> bool:
        """
        Determine whether an HTTP status code should be retried.
        """
        return status_code == 408 or status_code == 429 or 500 <= status_code < 600

    def _is_payment_required(self) -> bool:
        """
        Determine whether this query requires payment.

        Returns:
            False, because Mirror Node queries do not require payment.
        """
        return False

    @property
    def contract_id(self) -> ContractId | None:
        """Return the contract ID."""
        return self._contract_id

    def set_contract_id(
        self,
        contract_id: ContractId,
    ) -> MirrorNodeAccountBalanceQuery:
        """
        Set the contract ID and clear the account ID.

        Args:
            contract_id: The contract ID.

        Returns:
            This query instance.

        Raises:
            ValueError: If contract_id is None.
            TypeError: If contract_id is not a ContractId.
        """
        if contract_id is None:
            raise ValueError("contract_id must not be None")

        if not isinstance(contract_id, ContractId):
            raise TypeError("contract_id must be a ContractId.")

        self._contract_id = contract_id
        self._account_id = None

        return self

    def _make_request(self) -> Query:
        """
        Build the account balance query protobuf.

        Returns:
            Query: The constructed protobuf query.
        """
        request = Query()
        balance_query = request.cryptogetAccountBalance

        if self._account_id is not None:
            balance_query.accountID.CopyFrom(self._account_id._to_proto())

        elif self._contract_id is not None:
            balance_query.contractID.CopyFrom(self._contract_id._to_proto())

        return request

    def execute(
        self,
        client: Client,
        timeout: int | float | None = None,
    ) -> MirrorNodeAccountBalance:
        """
        Execute the query synchronously.

        Args:
            client (Client): The client used to determine the mirror node URL.
            timeout (int | float | None): Maximum duration for each HTTP request in seconds.

        Returns:
            The retrieved MirrorNodeAccountBalance.

        Raises:
            ValueError: If the query is not properly configured.
            PrecheckError: If the account ID is invalid.
            RuntimeError: If the mirror node request fails.
        """
        if client is None:
            raise ValueError("client must not be None")

        if timeout is None:
            timeout = getattr(client, "_request_timeout", 30.0)

        if self.account_id is None:
            raise ValueError("accountId must be set before executing MirrorNodeAccountBalanceQuery")

        url = self._build_url(client)

        body = self._fetch_body(url, timeout)

        try:
            root = body
            balance = MirrorNodeAccountBalance._from_json(root)
        except (ValueError, TypeError) as exc:
            raise ValueError("Mirror Node returned a malformed JSON response") from exc

        if balance is None:
            # The mirror node returns HTTP 200 with an empty balances array
            # when it does not know the requested account.
            raise PrecheckError(ResponseCode.INVALID_ACCOUNT_ID)

        return balance

    def _request(
        self,
        url: str,
        timeout: float,
    ) -> tuple[int, Any | None, Exception | None]:
        try:
            request = Request(
                url,
                headers={"Accept": "application/json"},
                method="GET",
            )

            response = urlopen(request, timeout=timeout)  # nosec B310

            return response.status, response, None

        except HTTPError as exc:
            return exc.code, None, None

        except (URLError, TimeoutError, OSError) as exc:
            return 0, None, exc

    def _fetch_body(
        self,
        url: str,
        timeout: float,
    ) -> dict[str, Any]:
        """
        Fetch and decode the mirror node response with retries.
        """
        last_exception: Exception | None = None

        for attempt in range(1, self._max_attempts + 1):
            status_code, response, request_exception = self._request(url, timeout)

            if request_exception is not None:
                last_exception = request_exception

                if attempt >= self._max_attempts:
                    raise RuntimeError(
                        f"Failed to fetch account balance after {attempt} attempts"
                    ) from request_exception

                self._warn_and_delay(attempt, request_exception)
                continue

            if status_code == 200:
                try:
                    return json.loads(response.read().decode("utf-8"))
                except ValueError as exc:
                    raise ValueError("Mirror Node returned a malformed JSON response") from exc

            if not self._should_retry_status(status_code) or attempt >= self._max_attempts:
                raise RuntimeError(f"Mirror Node error: HTTP {status_code}")

            last_exception = RuntimeError(f"HTTP {status_code}")
            self._warn_and_delay(attempt, last_exception)

        raise RuntimeError(f"Failed to fetch account balance after {self._max_attempts} attempts") from last_exception

    def _build_url(self, client: Client) -> str:
        """
        Build the mirror node balance endpoint URL.
        """
        mirror_rest_url = client.network.get_mirror_rest_url().rstrip("/")

        account_param = self._to_account_id_param(self._account_id)

        return f"{mirror_rest_url}/balances?account.id={quote(account_param, safe='')}"

    @staticmethod
    def _to_account_id_param(account_id: AccountId) -> str:
        """Convert an account ID to its mirror node URL representation."""
        return to_account_id_param(account_id)

    def _warn_and_delay(
        self,
        attempt: int,
        error: Exception,
    ) -> None:
        """
        Log a retry and wait using exponential backoff.
        """
        delay_ms = min(
            500 * (2**attempt),
            self._max_backoff * 1000,
        )

        LOGGER.warning(
            "Error fetching account balance during attempt #%s. Waiting %s ms before next attempt: %s",
            attempt,
            int(delay_ms),
            str(error),
        )

        time.sleep(delay_ms / 1000)

    def __str__(self) -> str:
        return f"MirrorNodeAccountBalanceQuery(account_id={self._account_id})"
