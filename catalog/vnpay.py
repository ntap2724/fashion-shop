import hashlib
import hmac
from urllib.parse import quote_plus


def canonical_query_string(params):
    pairs = []

    for key in sorted(params):
        if not key.startswith("vnp_"):
            continue

        if key in {
            "vnp_SecureHash",
            "vnp_SecureHashType",
        }:
            continue

        value = params[key]

        if value is None or value == "":
            continue

        encoded_key = quote_plus(
            str(key),
            safe="",
        )

        encoded_value = quote_plus(
            str(value),
            safe="",
        )

        pairs.append(
            f"{encoded_key}={encoded_value}"
        )

    return "&".join(pairs)


def create_secure_hash(params, hash_secret):
    query_string = canonical_query_string(params)

    return hmac.new(
        hash_secret.encode("utf-8"),
        query_string.encode("utf-8"),
        hashlib.sha512,
    ).hexdigest()


def is_valid_secure_hash(
    params,
    received_hash,
    hash_secret,
):
    if not received_hash or not hash_secret:
        return False

    expected_hash = create_secure_hash(
        params,
        hash_secret,
    )

    return hmac.compare_digest(
        expected_hash.lower(),
        str(received_hash).lower(),
    )


def order_id_from_txn_ref(txn_ref):
    if not txn_ref:
        return None

    txn_ref = str(txn_ref)

    if not txn_ref.startswith("ORDER-"):
        return None

    try:
        return int(
            txn_ref.removeprefix("ORDER-")
        )
    except ValueError:
        return None