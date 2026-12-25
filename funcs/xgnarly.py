import base64
import hashlib
import random
import time

MASK32 = 0xFFFFFFFF
DYNOSAUR_PARAM = "X-Dynosaur"
MS_TOKEN_PARAM = "msToken"
BOGUS_PARAM = "X-Bogus"
GNARLY_PARAM = "X-Gnarly"
BOGUS_VALUE = "1"
ALPHABET = "u09tbS3UvgDEe6r-ZVMXzLpsAohTn7mdINQlW412GqBjfYiyk8JORCF5/xKHwacP"
STANDARD = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
TO_CUSTOM = str.maketrans(STANDARD, ALPHABET)
ENVELOPE_TAG = 0x4B
CHACHA_INIT = (1196819126, 600974999, 3863347763, 1451689750)
FNV_OFFSET = 2166136260
FNV_PRIME = 16777619
SDK_VERSION = "5.3.3"
SCM_VERSION = "1.0.0.422"
ENV_CODE = 73
UB_CODE = 14
VM_STATE_HASH = 0x2E804A98
CANVAS_HASH = "1555365874"
WEBGL_HASH = "1459572065"
COMPONENT_VERSION = "1.0.0.3080"
DEVICE_HASH = "134ee36498f0a2fc00be81f910f67fe9"
PAGE = "www.tiktok.com/foryou"
CALL_SEQUENCE_START = 1
ENCODER_A = (103, 1, None, 2, 1)
ENCODER_B = (102, 0, 165, 1, 0)
SAFE = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~"
)


def escape(text):
    out = []
    for ch in text:
        if ch in SAFE:
            out.append(ch)
        else:
            out.extend(f"%{byte:02X}" for byte in ch.encode("utf-8"))
    return "".join(out)


def encode_query(pairs):
    return "&".join(f"{escape(k)}={escape(v)}" for k, v in pairs)


def hash_state(text):
    value = FNV_OFFSET
    for byte in text.encode("utf-8"):
        step = ((value ^ byte) * FNV_PRIME) & MASK32
        value = (step + ((step * 32) & MASK32)) & MASK32
    return value


def encode_field(text, config):
    xor_base, add_base, pre_xor, rotate, post_add = config
    size = max(len(text) + 2, 6)
    out = bytearray(size)
    for index, char in enumerate(text):
        value = (ord(char) ^ (xor_base + index)) & MASK32
        value = (value + add_base + (170 & index)) % 256
        if pre_xor is not None:
            value ^= pre_xor
        value = ((value << rotate) | (value >> (8 - rotate))) & 0xFF
        out[index] = ((value ^ 187) + post_add) % 256
    for index in range(len(text), size - 2):
        out[index] = (221 + index) & 0xFF
    out[size - 2] = 0
    out[size - 1] = len(text)
    return bytes(out)


def pack_payload(fields, lead_count=False):
    body = b"".join(
        bytes((key, 0, len(fields[key]))) + fields[key] for key in sorted(fields)
    )
    if lead_count:
        return bytes((len(fields),)) + body
    return body


def be(value, size):
    return int(value).to_bytes(size, "big")


def mix_state(timestamp, nonce, env_code):
    folded = ((timestamp >> 16) ^ (nonce >> 16) ^ timestamp ^ nonce) & 0xFFFF
    return folded | (env_code << 16)


def fold_checksum(values, mode):
    acc = MASK32
    for value in values:
        if isinstance(value, str):
            n = 0 if mode == 1 else int.from_bytes(value.encode("utf-8")[:4], "big")
        else:
            n = value
        acc ^= n & MASK32
    return acc & MASK32


def quarter_round(state, a, b, c, d):
    state[a] = (state[a] + state[b]) & MASK32
    state[d] ^= state[a]
    state[d] = ((state[d] << 16) | (state[d] >> 16)) & MASK32
    state[c] = (state[c] + state[d]) & MASK32
    state[b] ^= state[c]
    state[b] = ((state[b] << 12) | (state[b] >> 20)) & MASK32
    state[a] = (state[a] + state[b]) & MASK32
    state[d] ^= state[a]
    state[d] = ((state[d] << 8) | (state[d] >> 24)) & MASK32
    state[c] = (state[c] + state[d]) & MASK32
    state[b] ^= state[c]
    state[b] = ((state[b] << 7) | (state[b] >> 25)) & MASK32


def keystream(state, rounds):
    working = list(state)
    done = 0
    while done < rounds:
        quarter_round(working, 0, 4, 8, 12)
        quarter_round(working, 1, 5, 9, 13)
        quarter_round(working, 2, 6, 10, 14)
        quarter_round(working, 3, 7, 11, 15)
        done += 1
        if done >= rounds:
            break
        quarter_round(working, 0, 5, 10, 15)
        quarter_round(working, 1, 6, 11, 12)
        quarter_round(working, 2, 7, 12, 13)
        quarter_round(working, 3, 4, 13, 14)
        done += 1
    return [(working[i] + state[i]) & MASK32 for i in range(16)]


def crypt(key, rounds, payload):
    state = [*CHACHA_INIT, *(word & MASK32 for word in key)]
    length = len(payload)
    word_count = (length + 3) // 4
    words = [
        int.from_bytes(payload[4 * i : 4 * i + 4].ljust(4, b"\0"), "little")
        for i in range(word_count)
    ]
    offset = 0
    while offset + 16 < word_count:
        block = keystream(state, rounds)
        state[12] = (state[12] + 1) & MASK32
        for i in range(16):
            words[offset + i] ^= block[i]
        offset += 16
    block = keystream(state, rounds)
    for i in range(word_count - offset):
        words[offset + i] ^= block[i]
    return b"".join(word.to_bytes(4, "little") for word in words)[:length]


def seal(payload, key):
    rounds = (sum(word & 0xF for word in key) & 0xF) + 5
    ciphertext = crypt(key, rounds, payload)
    key_bytes = b"".join(int(word).to_bytes(4, "little") for word in key)
    position = (sum(key_bytes) + sum(ciphertext)) % (len(ciphertext) + 1)
    spliced = ciphertext[:position] + key_bytes + ciphertext[position:]
    raw = bytes((ENVELOPE_TAG,)) + spliced
    return base64.b64encode(raw).decode("ascii").translate(TO_CUSTOM)


def dynosaur_payload(query, user_agent, timestamp, nonce, page=None):
    fields = {
        0x21: encode_field("1", ENCODER_B),
        0x22: encode_field("1", ENCODER_B),
        0x23: encode_field("0", ENCODER_A),
        0x24: encode_field(str(mix_state(timestamp, nonce, ENV_CODE)), ENCODER_A),
        0x25: encode_field(str(CALL_SEQUENCE_START), ENCODER_A),
        0x26: encode_field(str(ENV_CODE), ENCODER_A),
        0x27: encode_field(str(timestamp), ENCODER_A),
        0x28: encode_field(WEBGL_HASH, ENCODER_A),
        0x29: encode_field("0", ENCODER_A),
        0x2A: encode_field(SDK_VERSION, ENCODER_A),
        0x2B: be(hash_state(""), 4),
        0x2C: encode_field(CANVAS_HASH, ENCODER_A),
        0x2D: encode_field("0", ENCODER_A),
        0x2E: be(hash_state(query), 4),
        0x2F: encode_field(str(CALL_SEQUENCE_START), ENCODER_A),
        0x30: be(hash_state(user_agent), 4),
        0x31: encode_field(SCM_VERSION, ENCODER_A),
        0x32: encode_field(COMPONENT_VERSION, ENCODER_A),
        0x33: encode_field(DEVICE_HASH, ENCODER_A),
        0x34: encode_field(str(nonce), ENCODER_A),
        0x35: encode_field(page or PAGE, ENCODER_A),
        0x36: encode_field(str(UB_CODE), ENCODER_A),
        0x37: encode_field("0", ENCODER_A),
        0x38: be(VM_STATE_HASH, 4),
        0x20: encode_field("0", ENCODER_A),
    }
    checksum = 0
    for key in sorted(fields):
        checksum ^= fields[key][1]
    fields[0x20] = encode_field(str(checksum), ENCODER_B)
    return pack_payload(fields)


def gnarly_payload(signed_query, user_agent, body, timestamp, nonce, nonce2):
    query_md5 = hashlib.md5(signed_query.encode("utf-8")).hexdigest()
    body_md5 = hashlib.md5(body).hexdigest()
    agent_md5 = hashlib.md5(user_agent.encode("utf-8")).hexdigest()
    mixed = mix_state(timestamp, nonce, ENV_CODE)
    covered = [
        0,
        ENV_CODE,
        UB_CODE,
        query_md5,
        body_md5,
        agent_md5,
        timestamp,
        int(CANVAS_HASH),
        nonce,
        SDK_VERSION,
        SCM_VERSION,
        CALL_SEQUENCE_START,
        CALL_SEQUENCE_START,
        CALL_SEQUENCE_START,
        mixed,
        nonce2,
    ]
    first = fold_checksum(covered, 2)
    second = fold_checksum([*covered, first], 1)
    fields = {
        0x00: be(second, 4),
        0x01: be(ENV_CODE, 2),
        0x02: be(UB_CODE, 2),
        0x03: query_md5.encode("ascii"),
        0x04: body_md5.encode("ascii"),
        0x05: agent_md5.encode("ascii"),
        0x06: be(timestamp, 4),
        0x07: be(int(CANVAS_HASH), 4),
        0x08: be(nonce, 4),
        0x09: SDK_VERSION.encode("ascii"),
        0x0A: SCM_VERSION.encode("ascii"),
        0x0B: be(CALL_SEQUENCE_START, 2),
        0x0C: be(CALL_SEQUENCE_START, 2),
        0x0D: be(CALL_SEQUENCE_START, 2),
        0x0E: be(mixed, 4),
        0x0F: be(nonce2, 4),
        0x10: be(first, 4),
    }
    return pack_payload(fields, lead_count=True)


def clock_nonce():
    return int(time.time() * 1_000_000) & MASK32


def sign(pairs, user_agent, ms_token="", body=b"", page=None):
    stamp = int(time.time())
    nonce = clock_nonce()
    nonce2 = (~clock_nonce()) & MASK32
    rng = random.Random()
    query = encode_query(pairs)
    dynosaur = seal(
        dynosaur_payload(query, user_agent, stamp, nonce, page=page),
        tuple(rng.getrandbits(32) for _ in range(12)),
    )
    sealed_query = f"{query}&{DYNOSAUR_PARAM}={dynosaur}&{MS_TOKEN_PARAM}={ms_token}"
    gnarly = seal(
        gnarly_payload(sealed_query, user_agent, body, stamp, nonce, nonce2),
        tuple(rng.getrandbits(32) for _ in range(12)),
    )
    return f"{sealed_query}&{BOGUS_PARAM}={BOGUS_VALUE}&{GNARLY_PARAM}={gnarly}"
