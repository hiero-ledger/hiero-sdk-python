# Hiero SDK in Python

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/hiero-ledger/hiero-sdk-python/badge)](https://scorecard.dev/viewer/?uri=github.com/hiero-ledger/hiero-sdk-python)
[![CII Best Practices](https://bestpractices.coreinfrastructure.org/projects/10697/badge)](https://bestpractices.coreinfrastructure.org/projects/10697)
[![License](https://img.shields.io/badge/license-apache2-blue.svg)](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)

A Python SDK for interacting with the Hedera Hashgraph platform.

> [!NOTE]
>**Python compatibility**
>
> The SDK supports Python ≥ 3.11 and is tested on Python 3.11–3.15. Newer Python versions may work but have not yet been validated.

## Quick Start

### Installing from PyPI

```bash
pip install --upgrade pip
pip install hiero-sdk-python
pip install python-dotenv
```

### Environment Configuration

Create a `.env` file in your project root with your Hedera testnet credentials.

**Full setup instructions:** [Setup Guide](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_developers/setup.md)

**Don't have testnet credentials?** Get them free at [Hedera Portal](https://portal.hedera.com/)

A sample file is provided: [.env.example](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/.env.example)


### Basic Usage

```python
import os
from dotenv import load_dotenv
from hiero_sdk_python import Network, Client, MirrorNodeAccountBalanceQuery, AccountId, PrivateKey

# Connect to testnet
load_dotenv()
network = Network("testnet")
client = Client(network)

operator_id = AccountId.from_string(os.getenv("OPERATOR_ID", ""))
operator_key = PrivateKey.from_string(os.getenv("OPERATOR_KEY", ""))

client.set_operator(operator_id, operator_key)

# Query account balance
balance = MirrorNodeAccountBalanceQuery(account_id=operator_id).execute(client)
print(f"Balance: {balance.hbars} HBAR")
```

---

## Documentation

### For SDK Users

- **[Running Examples](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_users/running_examples.md)** - Complete guide to all SDK operations with code examples
- **[Error Handling](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_users/error_handling.md)** - Exception types, response codes, and retry guidance
- **[Examples Directory](https://github.com/hiero-ledger/hiero-sdk-python/tree/main/examples)** - Ready-to-run example scripts

### For SDK Developers

- **[Contributing Guide](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/CONTRIBUTING.md)** - Start here!
- **[Setup Guide](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_developers/setup.md)** - First-time environment setup
- **[Windows Setup Guide](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_developers/setup_windows.md)** - Step-by-step guide for Windows users
- **[Workflow Guide](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_developers/workflow.md)** - Day-to-day development workflow
- **[Signing Guide](https://github.com/hiero-ledger/sdk-collaboration-hub/blob/main/guides/issue-progression/for-developers/signing.md)** - GPG and DCO commit signing (required)
- **[Rebasing Guide](https://github.com/hiero-ledger/sdk-collaboration-hub/blob/main/guides/issue-progression/for-developers/rebasing.md)** - Keep your branch up-to-date
- **[Merge Conflicts Guide](https://github.com/hiero-ledger/sdk-collaboration-hub/blob/main/guides/issue-progression/for-developers/merge_conflicts.md)** - Resolve conflicts
- **[Typing Guide](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_developers/types.md)** - Python type hints
- **[Linting Guide](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_developers/ruff.md)** - Code quality tools
- **[Security Analysis](docs/sdk_developers/bandit.md)** - Security analysis & vulnerability scanning

### Hedera Network Resources

- [Hedera Documentation](https://docs.hedera.com/)
- [Hedera Protobufs](https://github.com/hashgraph/hedera-protobufs)
- [Get Testnet Account](https://portal.hedera.com/) - Free testnet credentials
- [Hedera Testnet Guide](https://docs.hedera.com/hedera/networks/testnet)

### Other SDKs

- [Hiero JavaScript SDK](https://github.com/hiero-ledger/hiero-sdk-js)
- [Hiero Java SDK](https://github.com/hiero-ledger/hiero-sdk-java)
- [Hiero Go SDK](https://github.com/hiero-ledger/hiero-sdk-go)

---

## Running Tests

```bash
uv run pytest
```

**For contributors:** Tests run automatically via [Hiero Solo Action](https://github.com/marketplace/actions/hiero-solo-action) when you push to a branch.

**Learn more:**
- [Testing with Hiero Solo](https://dev.to/hendrikebbers/ci-for-hedera-based-projects-2nja)

---

## Community & Support

### Get Help

- **Discord**: - [Linux Foundation Decentralized Trust Discord](https://discord.gg/hyperledger) (signed in users can use this [direct link to the Python SDK Channel](https://discord.com/channels/905194001349627914/1336494517544681563))
- **General Hedera Support**: - [Hedera Developer Discord](https://discord.com/invite/hederahashgraph)
- **Issues**: [GitHub Issues](https://github.com/hiero-ledger/hiero-sdk-python/issues)

### Stay Updated

- **Blog**: [Hiero Blog](https://hiero.org/blog/)
- **Videos**: [LFDT YouTube Channel](https://www.youtube.com/@lfdecentralizedtrust/videos)
- **Community Calls**: [Hiero Calendar](https://zoom-lfx.platform.linuxfoundation.org/meeting/92041330205?password=2f345bee-0c14-4dd5-9883-06fbc9c60581) (Wednesdays, 2pm UTC)

---

### ⭐ Follow Us

If you find the Hiero Python SDK useful, here are three ways you can support the project and stay up-to-date **on the official repository page**: [**hiero-ledger/hiero-sdk-python**](https://github.com/hiero-ledger/hiero-sdk-python).

* **Star the Repository:** Click **Star** to bookmark the project and show your support.
* **Watch for Activity:** Click **Watch** to set your notification level, ensuring you stay updated on new features and releases.
* **Fork the Project:** Click **Fork** to create your own copy, the first step for contributions.

---

## Contributions

We welcome contributions! Whether you're:
- 🐛 Reporting bugs
- 💡 Suggesting features
- 📝 Improving documentation
- 💻 Writing code

**Start here:** [CONTRIBUTING.md](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/CONTRIBUTING.md)

---

## Pull Request Reviews

We welcome community reviews on our PRs.
Please use this link [PR Review Guidelines](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/docs/sdk_developers/pr_review_guidelines.md) to find a detailed guide on reviewing PRs.

---

## License

This project is licensed under the [Apache License 2.0](https://github.com/hiero-ledger/hiero-sdk-python/blob/main/LICENSE).

---

**Latest release:** Check [PyPI](https://pypi.org/project/hiero-sdk-python/) or [GitHub Releases](https://github.com/hiero-ledger/hiero-sdk-python/releases)
