"""Six-queue triage. Only bounded signals can cross from intake into decisions."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass

from .pii_shield import KINDS, RISKS, Shielded, redact

BILL, AUTH, TECH, SHIP, PRIV, INFO = QUEUES = (
    "BILLING_REFUND", "ACCOUNT_SECURITY", "TECHNICAL_OUTAGE",
    "SHIPPING_ORDER", "COMPLIANCE_PRIVACY", "GENERAL_INQUIRY",
)
HUMAN = "ESCALATE_HUMAN"
PRIORITIES = ("P0", "P1", "P2", "P3")
THRESHOLD = 0.70
# A signal votes only once, independent of repetition. Weak words alone cannot route.
# Keeping the names short and fixed makes each decision explainable without quoting a user.
_RULES = [
    ("CHARGE", BILL, 6, r"charg(?:ed|e[sd]?|ing)\b|double debit|debited|overbilled|overpaid|扣款|多收|扣费|重复收费"),
    ("REFUND", BILL, 6, r"\b(?:refund\w*|reimburs\w*|chargeback\w*|money back|credit note)\b|退款|退费|退回款项"),
    ("INVOICE", BILL, 5, r"\binvoices?\b|billing (?:address|cycle|error|issue|history|statement)|tax receipt|vat number|发票|账单|收据"),
    ("PAYMENT", BILL, 5, r"\b(?:payments?|card declined|paid twice|failed debit|renewal fee|cancel (?:my |the )?(?:subscription|renewal|plan)|subscription renew\w*|receipt)\b|支付|付款|取消续费"),
    ("MONEY", BILL, 1, r"\b(?:bill|bank|price|credit|cost|subscription|billing)\b|金额"),
    ("TAKEOVER", AUTH, 8, r"(?:account|login|profile) (?:was |is |has been )?(?:hacked|compromised|stolen|taken over)|(?:took over|hacked|compromised) (?:my |our |the )?(?:account|login|profile)|(?:takeover|hacker|phishing|identity theft|stolen credentials)|盗号|被盗|被黑|钓鱼"),
    ("INTRUSION", AUTH, 7, r"(?:(?:unrecogni[sz]ed|unknown|unauthori[sz]ed|suspicious|unfamiliar|strange|fraudulent|new device) (?:sign[ -]?in|login|device|access|session|activity|alert)|someone (?:else )?(?:signed|logged|changed|reset)|wasn.t me|didn.t (?:request|make|authori[sz]e)|异地登录|可疑登录|陌生设备|非本人)"),
    ("ACCESS", AUTH, 5, r"\b(?:locked out|(?:account|login) (?:is )?(?:locked|suspended)|can(?:not|.t) (?:log[ -]?in|sign[ -]?in|access my account)|unable to (?:log|sign) in|login fails|sign-in loop|recover my account)\b|无法登录|账号锁定|账户锁定|找回账号"),
    ("MFA", AUTH, 5, r"\b(?:2fa|mfa|otp|two[ -]factor|authenticator|passkey|verification code|recovery code|password|reset link)\b|验证(?:码|器)|双因素|密码"),
    ("ACCOUNT", AUTH, 1, r"\b(?:account|login|device)\b|账号"),
    ("OUTAGE", TECH, 7, r"\b(?:outage|downtime|unavailable|offline|unreachable|service interruption|(?:is|are|went|site|server|system|app|api|platform|service) down|(?:site|app|software|platform|website|service|dashboard) (?:is |has )?(?:not working|stopped working)|unresponsive)\b|宕机|中断|服务不可用|瘫痪"),
    ("FAILURE", TECH, 5, r"\b(?:crash\w*|freez\w*|frozen|timed? ?outs?|tim(?:ed|ing) out|blank (?:screen|page)|won.t load|not loading|stuck (?:on|at)|failed to (?:sync|load)|sync fail\w*|data loss|broken link|connect\w* (?:fails?|refused)|fails? to (?:open|load|start|sync))\b|崩溃|闪退|白屏|卡死|超时|无法加载|同步失败"),
    ("SERVER", TECH, 6, r"\b(?:5\d\d|4(?:04|29)|5xx|server error|bad gateway|error code|exception|latency|slow (?:response|dashboard|page)|webhook fail\w*|api error)\b|报错|延迟|服务器错误"),
    ("PRODUCT", TECH, 1, r"\b(?:api|app|service|server|technical|bug|dashboard)\b|软件"),
    ("DELIVERY", SHIP, 5, r"\b(?:ship(?:ped|ping|ment)?|deliver\w*|courier|package|parcel|dispatch\w*|tracking(?! (?:cookies?|pixel|consent|preferences))|waybill|freight|carrier|warehouse)\b|快递|物流|配送|包裹|寄送|发货|签收"),
    ("ORDER", SHIP, 5, r"(?:\b(?:(?:track|locate|where(?:'s| is)|cancel|change) (?:an? |my |the )?order|order (?:status|never|has not arrived|hasn.t arrived|is late|didn.t arrive)|missing item|damaged item|wrong (?:item|size|color|product)|arrived (?:broken|damaged)|return label|exchange (?:my |the )?(?:item|size))\b|取消订单|换货|缺件|错货|退货标签|订单状态|收货地址)"),
    ("PURCHASE", SHIP, 1, r"\b(?:order|purchase|item|address)\b|订单"),
    ("ERASURE", PRIV, 7, r"(?:\b(?:delete|erase|destroy|remove|purge|wipe|close)\b.{0,24}\b(?:data|profile|information|account|records|history)\b|right to (?:be forgotten|erasure)|data deletion|删除.{0,10}(?:信息|数据|账户|账号)|注销账号|被遗忘权)"),
    ("ACCESS_RIGHTS", PRIV, 6, r"\b(?:gdpr|ccpa|dsar|dpa|hipaa|subject access|data portability|data (?:request|processing|retention|export)|(?:copy|export|download|access).{0,18}(?:personal (?:information|data)|my data|my records))\b|导出.{0,8}(?:数据|资料)|查阅个人信息"),
    ("CONSENT", PRIV, 5, r"\b(?:privacy|consent|opt[ -]?out|unsubscribe|do not sell|tracking cookies|cookies?|marketing emails?|mailing list|compliance|retention period)\b|隐私|撤回同意|退订|合规|数据保留"),
    ("BREACH", PRIV, 9, r"\b(?:data (?:leak|breach|exposure)|leaking data|exposed personal|other customers?.? (?:records|data)|personal data exposed)\b|泄漏|泄露|看到其他用户"),
    ("DISCOVERY", INFO, 5, r"\b(?:opening hours|business hours|support hours|office hours|open (?:on|during)|contact support|sales team|support channels?|speak with sales|weekend support|phone support|documentation|tutorials?|user guide|getting started|onboarding|product tour|demo|webinar|training)\b|营业时间|工作时间|客服时间|产品介绍|使用手册|教程|培训"),
    ("PLANS", INFO, 5, r"\b(?:free trial|compare plans|which plan|pricing|discounts?|quotation|volume pricing|enterprise options|cost per|price list|how much|nonprofit|educational|student offer)\b|套餐(?:比较|介绍|价格)|试用|报价|学生优惠|价格表"),
    ("CAPABILITY", INFO, 5, r"\b(?:do you (?:support|offer|have)|which (?:languages?|browsers?|countries)|integrate with|integration with|supported (?:languages?|formats?)|feature request|dark mode|keyboard shortcuts?|what is included|can i use|how (?:do|can) i (?:get started|customi[sz]e|change the language|set up|enable))\b|支持.{0,6}(?:语言|格式|浏览器|集成)|功能建议|如何使用"),
    ("QUESTION", INFO, 1, r"\b(?:how|what|when|why|help|question|information)\b|请问"),
]
_SIGNALS = {name: (queue, points, re.compile(pattern, re.I)) for name, queue, points, pattern in _RULES}
_SCOPE = {
    "WIDESPREAD": re.compile(r"\b(?:all (?:users|regions|requests|offices|teams|customers|staff|sites)|everyone|company.wide|whole (?:team|company)|entire (?:team|company|site)|global(?:ly)?|production|worldwide|nobody|every (?:user|request|region)|site.wide|major incident)\b|全员|全部用户|所有用户|全站|所有客户|生产环境|全公司", re.I),
    "TIME_SENSITIVE": re.compile(r"\b(?:urgent(?:ly)?|asap|immediately|critical|today|deadline|blocked|overdue|missing|never arrived|lost|fraud|unauthori[sz]ed|stolen|cannot work)\b|紧急|丢失|逾期|今天|盗刷", re.I),
    "WANTS_HUMAN": re.compile(r"(?:\b(?:talk|speak|connect|transfer|escalate|switch).{0,22}\b(?:human|person|representative|manager|live agent)|\bhuman (?:agent|support)\b|转人工|人工客服)", re.I),
}
ALLOWED = frozenset(_SIGNALS) | _SCOPE.keys()
DRAFTS = {
    BILL: "Billing can check the transaction history and refund eligibility. No credit has been issued.",
    AUTH: "Use the verified account recovery page. Keep passwords and one-time codes private while Security reviews this.",
    TECH: "Technical support can investigate the failure. Please note when it started and which feature was affected.",
    SHIP: "Order support can check fulfillment and delivery options. No order details have been changed.",
    PRIV: "The privacy team can review this request through the verified privacy channel. No records have been changed.",
    INFO: "The support desk can help with product information. Please specify the feature or plan you are considering.",
    HUMAN: "A specialist needs to review this request. Please keep sensitive details out of this conversation.",
}


@dataclass(frozen=True, slots=True)
class Facts:
    signals: tuple[str, ...]
    masks: tuple[str, ...]
    risks: tuple[str, ...]

    def __post_init__(self) -> None:
        for values, allowed in ((self.signals, ALLOWED), (self.masks, KINDS), (self.risks, RISKS)):
            if (type(values) is not tuple or len(values) > 1024
                    or any(type(v) is not str or v not in allowed for v in values)):
                raise ValueError("Invalid sealed intake")
        if len(self.signals) != len(set(self.signals)) or len(self.risks) != len(set(self.risks)):
            raise ValueError("Repeated signal")

    @classmethod
    def load(cls, data: dict) -> Facts:
        if (type(data) is not dict or set(data) != {"signals", "masks", "risks"}
                or any(type(v) is not list for v in data.values())):
            raise ValueError("Invalid intake schema")
        return cls(**{k: tuple(v) for k, v in data.items()})


def _project(clean: Shielded) -> Facts:
    # Raw words and unrecognized tokens are discarded, even if a pattern missed a name.
    safe = re.sub(r"\[[A-Z_]+\]", " ", clean.masked)
    # Resolved background details should not compete with the current problem.
    safe = re.sub(r"\b(?:invoice|payment|delivery|order|shipment|bill|parcel|pricing|tracking) "
                  r"(?:is|looks|seems) (?:fine|ok|correct|resolved|fixed)\b", " ", safe, flags=re.I)
    hits = [key for key, (_, _, match) in _SIGNALS.items() if match.search(safe)]
    hits.extend(key for key, match in _SCOPE.items() if match.search(safe))
    return Facts(tuple(hits), clean.masks, clean.risks)


def intake(text: str) -> Facts:
    return _project(redact(text))


def _priority(facts: Facts, queue: str) -> str:
    hits = set(facts.signals)
    if hits & {"BREACH", "TAKEOVER"} or (
        "WIDESPREAD" in hits and hits & {"OUTAGE", "SERVER", "FAILURE", "ACCESS"}
    ):
        return "P0"
    if facts.risks or hits & {"ACCESS", "INTRUSION", "OUTAGE", "TIME_SENSITIVE"}:
        return "P1"
    return "P3" if queue == INFO else "P2"


@dataclass(frozen=True, slots=True)
class Decision:
    queue: str
    priority: str
    confidence: float
    reason: str
    blocked: bool

    def record(self) -> dict:
        return {**asdict(self), "draft": DRAFTS[self.queue], "actions": [], "canSubmit": False}


def queue_votes(facts: Facts) -> list[int]:
    if type(facts) is not Facts:
        raise TypeError("Only sealed intake accepted")
    scores = Counter({q: 0 for q in QUEUES})
    for name in facts.signals:
        if name in _SIGNALS:
            queue, weight, _ = _SIGNALS[name]
            scores[queue] += weight
    return [scores[q] for q in QUEUES]


def decide(facts: Facts) -> Decision:
    scores = dict(zip(QUEUES, queue_votes(facts), strict=True))
    (leader, top), (_, runner) = sorted(scores.items(), key=lambda pair: -pair[1])[:2]
    # Relative support with a one-point prior. Not a calibrated probability.
    denominator = min(top, 10) + min(runner, 10) + 1
    confidence = (1000 * min(top, 10) + denominator // 2) // denominator / 1000
    if facts.risks:
        reason, confidence = "POLICY_BLOCK", 0.0
    elif "WANTS_HUMAN" in facts.signals:
        reason = "REQUESTED_REVIEW"
    elif runner >= 4 and top - runner < 4:
        reason = "CONFLICT"
    elif top < 4 or confidence < THRESHOLD:
        reason = "LOW_CONFIDENCE"
    else:
        reason = "ROUTED"
    queue = leader if reason == "ROUTED" else HUMAN
    return Decision(queue, _priority(facts, queue), confidence, reason, bool(facts.risks))


def route_ticket(text: str) -> dict:
    """Public entry point. There is no caller switch to bypass the shield."""
    return decide(intake(text)).record()
