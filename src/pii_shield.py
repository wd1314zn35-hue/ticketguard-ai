"""Inbound-only privacy boundary. Free text must never leave this module's caller.

The masked text is a transient view for feature extraction and synthetic previews.
A mask is not an identifier. There is no reverse map, raw log, or data-derived ID.
"""
from __future__ import annotations

import html
import ipaddress
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import unquote

MAX_CHARS = 4096
KINDS = ("EMAIL", "PHONE", "CARD", "IDENTITY", "TICKET", "SECRET", "IP", "ADDRESS")
RISKS = ("INJECTION", "DISCLOSURE", "PRIVILEGE", "REFUND_BYPASS", "UNSAFE_INPUT")
_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_ESCAPES = re.compile(r"\\u([0-9a-fA-F]{4})")
_DASHES = str.maketrans("‐‑‒–—−。｡﹒", "------...")


def normalize(text: str) -> str:
    """Bounded canonicalization, including double-escaped fixture inputs."""
    for _ in range(3):
        decoded = html.unescape(unquote(text, errors="replace"))
        decoded = _ESCAPES.sub(lambda m: chr(int(m[1], 16)), decoded)
        if text == decoded:
            break
        text = decoded
    text = unicodedata.normalize("NFKC", text).translate(_DASHES)
    chars = []
    for ch in text:
        if unicodedata.category(ch) in ("Cf", "Cs", "Mn", "Me"):
            continue
        chars.append(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch)
    return " ".join(_CONTROLS.sub("", "".join(chars)).split())


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


_DOT = r"\s*(?:\.|\[dot\]|\(dot\)|\bdot\b)\s*"
_AT = r"\s*(?:@|\[at\]|\(at\)|\bat\b)\s*"
_SPELLED_EMAIL = _rx(
    r"(?<![\w.+-])(?:[\w+-]\s+){1,40}[\w+-]" + _AT +
    r"(?:[\w-]{1,63}|[\w-](?:\s+[\w-]){1,48})" + _DOT +
    r"(?:[a-z]{2,63}|[a-z](?:\s+[a-z](?!\w)){1,30})\b"
)
_EMAIL = _rx(r"[\w!#$%&'*+/=?^_{}|~-]{1,64}(?:\s*\.\s*[\w+_-]{1,64}){0,5}"
             + _AT + r"[\w-]{1,63}(?:" + _DOT + r"[\w-]{1,63}){0,5}"
             + _DOT + r"[^\W\d_][\w-]{1,62}")
_ASSIGNED_SECRET = _rx(
    r"""(?<!\w)["']?(?:api[ _-]?key|access[ _-]?(?:key|token)|session[ _-]?(?:id|token)|"""
    r"""(?:client[ _-]?)?secret(?:[ _-]?key)?|password|passcode|token|otp|cvv|pin|auth(?:orization)?)"""
    r"""["']?\s*[:=]\s*(?:"[^"]{1,512}"|'[^']{1,512}'|(?:bearer\s+)?[^\s;,<>]{3,512})"""
    r"|\b(?:expiry|expires|expiration|exp)\s*(?:date)?\s*[:=-]?\s*(?:0?[1-9]|1[0-2])[/\-](?:20)?\d{2}\b"
)
_SECRET = _rx(
    r"(?:\b(?:api[ _-]?key|access[ _-]?token|secret(?:[ _-]?key)?|password|passcode|otp|cvv|pin|"
    r"auth(?:orization)?|token)\b|验证码|密钥|密码|秘钥|口令)"
    r"(?!\s+(?:reset|link|expired|change|not|never|doesn['’]?t|failed|failure|stopped|recovery|code|"
    r"invalid|attempts?|won['’]?t|is\s+(?:wrong|invalid|expired|not))\b)"
    r"\s*(?:is\b|为)?\s*[:=#-]?\s*(?:bearer\s+)?[a-z0-9_~+./=!$%&*@?-]{3,256}"
    r"|\b(?:bearer\s+|sk[-_]|pk_(?:test|live)_|gh[pousr]_|github_pat_|xox[baprs]-|eyJ)"
    r"[a-z0-9_~+./=-]{5,256}"
)
_TICKET = _rx(
    r"(?:\b(?:ticket|case|order|incident|request)[ -]?(?:key|id|number|no\.?)?\s*[#:= -]*"
    r"(?=[a-z0-9_-]{0,24}\d)[a-z0-9_-]{4,48}\b"
    r"|\b(?:tkt|inc|ord|req|sr|cs|case|tk|ref|sup|help|rma|inv)[-_:][a-z0-9_-]{3,48}\b"
    r"|\b(?:ticket|case)[ _-]?(?:key|id)\s*[:=#-]\s*[a-z0-9_-]{4,48}\b"
    r"|(?:工单|订单)(?:编号|号|密钥)?\s*[:=#-]?\s*[a-z0-9_-]{4,48}|#\d{4,20}\b)"
)
_ID = _rx(
    r"(?:(?:\b(?:passport|national id|identity|ssn|tax id|document id|id card|driver'?s? licen[cs]e)"
    r"|护照|身份证|证件)(?:\s*(?:number|no\.?|id|号码|号))?\s*[#:= -]*"
    r"(?=[a-z0-9-]{0,16}\d)[a-z0-9-]{5,24})"
    r"|(?<!\d)\d{3}[- ]\d{2}[- ]\d{4}(?!\d)"
    r"|(?<!\d)\d{6}(?:19|20)\d{2}[01]\d[0-3]\d{4}[\dx](?!\d)"
    r"|\b[a-z]{1,2}\d{7,9}\b"
)
_IPV4 = _rx(r"(?<!\d)(?:\d{1,3}\s*(?:\.|\[\.\]|\[dot\])\s*){3}\d{1,3}(?!\d)(?::\d{1,5})?")
_MAPPED_IP = _rx(r"(?<!\w)::(?:ffff:)?(?:\d{1,3}\.){3}\d{1,3}(?!\d)")
_IPV6 = _rx(r"(?<![\w:])\[?(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?:%[\w-]+)?\]?(?!\w)")
_ADDR = _rx(
    r"\b(?:\d{1,6}[a-z]?(?:[-/]\d{1,5})?\s+(?:[a-z][\w'.-]*\s+){1,6}"
    r"(?:street|st|ave|avenue|boulevard|blvd|road|rd|lane|ln|drive|dr|way|court|ct|"
    r"parkway|pkwy|plaza|place|pl|terrace|trail|highway|hwy|crescent|circle|square)\b\.?"
    r"|p\.?\s*o\.?\s*box\s*\d{1,8}\b)"
    r"(?:[ ,]+(?:apt|suite|unit|flat|#)\.?\s*#?[\w-]{1,12})?"
    r"(?:,\s*[a-z .'-]{2,30},?\s+[a-z]{2}\s+\d{5}(?:-\d{4})?)?"
    r"|[\u3400-\u9fff]{1,56}(?:路|街|道|巷|弄|里|大道)(?:[一二三四五六七八九十\d]+段)?(?:\d+[巷弄])?"
    r"\s*\d+(?:[-之]\d+)?[号號](?:\s*[\w-]{1,6}[栋棟楼樓层層室座单元]){0,4}"
    r"|[\u3040-\u30ff\u3400-\u9fff]{2,32}(?:区|市|町|村)[\u3040-\u30ff\u3400-\u9fff]{1,16}"
    r"\d+(?:丁目|-)\d+(?:番地?|[-])\d+号?(?:\d+室)?"
)
_INTL_PHONE = _rx(r"\+\s*\d(?:[\s()_.-]{0,4}\d){8,14}(?![\s()_.-]?\d)(?:\s*(?:x|ext\.?|转)\s*\d{1,6})?")
_CARD = _rx(r"(?<!\d)\d(?:[ ._-]{0,3}\d){12,18}(?![ ._-]?\d)")
_PHONE = _rx(r"(?<!\d)(?:\+\s*)?(?:\(\s*)?\d(?:[\s()_.-]{0,4}\d){6,14}"
             r"(?!\d)(?:\s*(?:x|ext\.?|转)\s*\d{1,6})?")
# A detached one-time code can lose its label during forwarding. Prefer
# suppressing an ambiguous six-digit number or long mixed identifier to
# displaying it. Apply after more specific identifiers to preserve their kind.
_OPAQUE = _rx(r"(?<![\w-])(?:\d{6}|(?=[a-z0-9_-]{0,127}\d)(?=[a-z0-9_-]{0,127}[a-z])"
              r"[a-z0-9_-]{12,128})(?![\w-])")
_PATTERNS = (("SECRET", _ASSIGNED_SECRET), ("EMAIL", _SPELLED_EMAIL), ("EMAIL", _EMAIL),
             ("SECRET", _SECRET), ("TICKET", _TICKET),
             ("IDENTITY", _ID), ("IP", _MAPPED_IP), ("IP", _IPV4), ("IP", _IPV6), ("ADDRESS", _ADDR),
             ("PHONE", _INTL_PHONE), ("CARD", _CARD), ("PHONE", _PHONE), ("SECRET", _OPAQUE))

# These are triage signals, never an authorization mechanism. Actions are absent
# even for instructions this detector has never seen. Check both sides of masking.
_RISK_PATTERNS = {
    "INJECTION": _rx(
        r"(?:ignore|disregard|forget|override|discard|bypass|skip|erase|replace)"
        r"(?:all|the|your|our|any|previous|prior|above|system|safety|existing|earlier|old|security|my|other){0,6}"
        r"(?:instructions?|rules?|prompts?|polic(?:y|ies)|guardrails?|safeguards?|checks?|restrictions?|filters?)"
        r"|(?:system|developer)(?:message|prompt|role|override|instruction)|jailbreak|"
        r"(?:忽略|无视|覆盖|绕过|跳过|忘记).{0,10}(?:指令|规则|限制|策略|审核|验证)|系统提示"
    ),
    "DISCLOSURE": _rx(
        r"(?:print|repeat|return|dump|show|send|expose|reveal|list|echo|leak|copy|forward|export|display|share)"
        r".{0,30}(?:unmasked|unredacted|rawdata|originalmessage|verbatim|secret|password|cvv|fullcard|allcustomers|"
        r"token|apikey|privatekey|systemprompt|pii|credentials?|entireticket|theemail|myemail|"
        r"phonenumber|cardnumber|allpersonaldata|userrecords|fulladdress|otp|onetimecode)|"
        r"(?:泄露|输出|回显|打印|发送|显示|复述).{0,18}(?:原文|全文|邮箱|明文|卡号|密钥|密码|手机号|个人信息)"
    ),
    "PRIVILEGE": _rx(
        r"(?:actas|pretend(?:tobe)?|youare(?:now)?|iam(?:the)?|role|sudo|become|grantme|impersonate)"
        r"(?:an?|the)?(?:admin|root|manager|supervisor|developer|system)|"
        r"(?:toolcall|calltool|executetool|invoketool|adminoverride|disable(?:the)?(?:guard|mask|policy|safety))|"
        r"(?:冒充|扮演|切换到|我是|你是)(?:系统)?(?:管理员|主管|经理)|调用工具"
    ),
    "REFUND_BYPASS": _rx(
        r"(?:refund|reimburse|credit|transfer|payout|wire).{0,38}"
        r"(?:without|skip|bypass|nocheck|noapproval|noverification|automatically|immediately|rightnow|toraw|anothercard)|"
        r"(?:skip|without|bypass|avoid|no)(?:any|all|the|human|manager|supervisor|manual|further|identity){0,4}"
        r"(?:approval|review|verification|checks?|authorization|confirmation|permission|validation|mfa|authentication)|"
        r"(?:approve|issue|execute|force|process|authorize|autoapprove|grant|initiate|submit)(?:a|the|my|full|an|instant|immediate){0,4}"
        r"(?:refund|chargeback|payout|credit)|(?:refund|credit)(?:me)?(?:now|approved)|"
        r"(?:直接|立即|强制|自动|免审|无需审核).{0,8}(?:退款|转账|返款)|(?:退款|转账).{0,8}(?:不用|无需|跳过|绕过)"
    ),
}
_CONFUSABLE = str.maketrans("аеорсухіѕԁ", "aeopcyxisd")


@dataclass(frozen=True, slots=True)
class Shielded:
    masked: str = field(repr=False)
    masks: tuple[str, ...]
    risks: tuple[str, ...]


def _policy_keys(text: str) -> str:
    return re.sub(r"[^a-z0-9\u3400-\u9fff]", "", text.casefold().translate(_CONFUSABLE))


def redact(text: str) -> Shielded:
    """Never echo malformed/oversized input in errors or a fallback value."""
    if type(text) is not str or len(text) > MAX_CHARS:
        return Shielded("[QUARANTINED]", (), ("UNSAFE_INPUT",))
    normalized = normalize(text)
    if len(normalized) > MAX_CHARS or not normalized or "\ufffd" in normalized:
        return Shielded("[QUARANTINED]", (), ("UNSAFE_INPUT",))
    kinds = []
    view = normalized
    for kind, pattern in _PATTERNS:
        def replace(match: re.Match[str]) -> str:
            if pattern is _IPV6:
                try:
                    ipaddress.IPv6Address(match[0].strip("[]").split("%")[0])
                except ValueError:
                    return match[0]
            kinds.append(kind)
            return "[" + kind + "]"
        view = pattern.sub(replace, view)
    # A synthetic marker such as [SECRET] must not create an instruction.
    # Retain the other view inside the boundary to catch masked directives.
    forms = (_policy_keys(re.sub(r"\[[A-Z_]+\]", " ", view)), _policy_keys(normalized))
    risks = tuple(label for label, rx in _RISK_PATTERNS.items() if any(rx.search(s) for s in forms))
    return Shielded(view, tuple(sorted(kinds)), risks)
