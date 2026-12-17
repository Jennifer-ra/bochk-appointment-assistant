"""Only a labelled reference on the bank's success page counts as a booking."""

import re

SUCCESS = re.compile(
    r"预约(?:申请)?(?:已[获被]接纳|已获确认|已确认|已成功|成功|办理成功)|成功预约|"
    r"appointment (?:has been |is )?(?:confirmed|successful|booked successfully)",
    re.I,
)
FAILURE = re.compile(
    r"未能|未成功|未确认|不成功|尚未|失败|错误|无效|取消成功|"
    r"(?:未|没有|并非|非|不能|无法|未有)(?:成功)?预约|预约(?:申请)?(?:不|未|尚未)|"
    r"预约(?:已)?(?:取消|撤销)|not (?:a |yet )?successful|not (?:yet )?booked|cancelled|"
    r"已满|逾时|超时|重复预约|未完成|pending|unsuccessful|failed|not (?:yet )?confirmed|invalid|expired",
    re.I,
)
NUMBER = re.compile(
    r"(?:预约(?:参考)?(?:编号|号码)|(?:appointment |booking |reference |confirmation |appointment reference )"
    r"(?:number|no\.?)|appointment id|reference:)"
    r"\s*(?:为|為|是|is\b)?\s*[:：#]?\s*([A-Za-z0-9][A-Za-z0-9/-]{4,38}[A-Za-z0-9])"
    r"(?=$|[\s。，、,;；.）)\]】])",
    re.I,
)


def receipt_number(visible_text):
    text = visible_text.translate(
        str.maketrans(
            "預約編號參確認獲辦敗錯誤無滿時複納請沒並銷",
            "预约编号参确认获办败错误无满时复纳请没并销",
        )
    )
    if (
        FAILURE.search(text)
        or not SUCCESS.search(text)
        or re.search(
            r"(?:若|如|如果|假设|當|当)\s*(?:您|你)?(?:预约|成功预约)|(?:预约成功|成功预约)[后後]|示例|example|样本|樣本",
            text,
            re.I,
        )
    ):
        return None
    if any(re.match(r"\s*[*＊•…]", text[m.end() :]) for m in NUMBER.finditer(text)):
        return None
    values = {
        m[1]
        for m in NUMBER.finditer(text)
        if re.search("[0-9]", m[1]) and not re.search(r"X{3,}", m[1], re.I)
    }
    return values.pop() if len(values) == 1 else None
