"""
Meitu Native Signature Generator (Reverse Engineered from libnativeff.so)
Algorithm:
  1. Concatenate path (without leading slash).
  2. Collect all parameter values (+ optional access_token from header).
  3. Sort all parameter values lexicographically (ASCII sort).
  4. Append secret salt: 'qA#QH=M+Ns&q+Z&J' (for api.account.meitu.com).
  5. Append sigTime (millisecond epoch timestamp as string).
  6. Append v1.3 constant salt: 'Tw5AY783H@EU3#XC'.
  7. Compute standard MD5 hex digest (32 chars).
  8. Perform pairwise adjacent character swap: (0<->1, 2<->3, ..., 30<->31).
  9. Result is the final 'sig'.
"""
import time
import hashlib

ACCOUNT_SALT = "qA#QH=M+Ns&q+Z&J"
V13_SALT     = "Tw5AY783H@EU3#XC"

def pairwise_swap(hex_str: str) -> str:
    """Swaps adjacent pairs of characters in a 32-char hex string."""
    chars = list(hex_str)
    for i in range(0, 32, 2):
        chars[i], chars[i + 1] = chars[i + 1], chars[i]
    return "".join(chars)

def generate_sig(path: str, params: list or dict, access_token: str = "", sig_time: str = None, salt: str = ACCOUNT_SALT) -> tuple:
    """
    Generates Meitu sig, sigTime, and sigVersion for any request.
    
    Args:
        path: URL path (e.g. '/common/send_email_verify_code.json' or 'account/create.json')
        params: List of (key, value) tuples or dict of query/body parameters
        access_token: Optional Access-Token header value if present
        sig_time: Optional millisecond timestamp string. If None, current time is used.
        salt: App client context salt. Defaults to Meitu Account SDK salt.
        
    Returns:
        (sig, sig_time, '1.3')
    """
    if sig_time is None:
        sig_time = str(int(time.time() * 1000))
        
    clean_path = path.lstrip("/")
    
    if isinstance(params, dict):
        param_pairs = list(params.items())
    else:
        param_pairs = list(params)
        
    # Collect only parameter values (excluding sig, sigVersion, sigTime if present)
    vals = [str(v) for k, v in param_pairs if k not in ("sig", "sigVersion", "sigTime")]
    
    # Prepend or append access_token if present in request headers
    if access_token:
        vals.append(str(access_token))
        
    # Sort values lexicographically (std::set<std::string> behavior in libnativeff.so)
    sorted_values_str = "".join(sorted(vals))
    
    # Exact concatenation formula confirmed via Unicorn ARM64 emulation
    raw_str = f"{clean_path}{sorted_values_str}{salt}{sig_time}{V13_SALT}"
    
    # Compute MD5
    m = hashlib.md5(raw_str.encode("utf-8")).hexdigest()
    
    # Pairwise swap
    sig = pairwise_swap(m)
    
    return sig, sig_time, "1.3"

def sign_params(path: str, params: dict, access_token: str = "") -> dict:
    """
    Convenience helper that appends sig, sigTime, sigVersion into params dict.
    """
    sig, sig_time, sig_ver = generate_sig(path, params, access_token=access_token)
    signed = dict(params)
    signed["sig"] = sig
    signed["sigTime"] = sig_time
    signed["sigVersion"] = sig_ver
    return signed

if __name__ == "__main__":
    # Self-test using captured sample
    test_params = [
        ("abroad", "1"), ("client_channel_id", "google"), ("client_model", "SM-A536E"),
        ("zip_version", "4.14.0.1.0"), ("version", "12.17.8"), ("client_id", "1089867602"),
        ("client_language", "en"), ("gnum", "13933413767420463"), ("device_name", "Samsung-SM-A536E"),
        ("os_type", "android"), ("sdk_version", "4.2.9"), ("client_os", "12"), ("client_network", "WIFI")
    ]
    tok = "_v2NGNkYjg5YWYjMTc5NjU3NjgzOSMwIzg2Izg2Y2VkMzkyNTRkYWUwNGNjYWJkMGVkMjMyMGViOWIyZmIjQUxJX1lVTiNCSl9IVyM2YTllZWY0Nw=="
    test_time = "1788805377837"
    expected = "4ff7180bfc4e3c243638b0fca4cca5eb"
    
    sig, _, _ = generate_sig("/common/suggest_phone_cc.json", test_params, access_token=tok, sig_time=test_time)
    assert sig == expected, f"Self-test failed: got {sig}, expected {expected}"
    print("[meitu_signer] Self-test PASSED! Exact match:", sig)
