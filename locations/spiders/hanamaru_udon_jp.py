import json
import re
from typing import Iterable

from scrapy.http import Response

from locations.categories import Categories, Extras, PaymentMethods, apply_category, apply_yes_no, map_payment
from locations.hours import DAYS, DAYS_JP, DAYS_WEEKDAY, OpeningHours, day_range
from locations.items import Feature
from locations.storefinders.location_cloud import LocationCloudSpider

FLAGS = {
    "駐車場": Extras.PARKING,
    "デリバリーサービス": Extras.DELIVERY,
    "テイクアウト": Extras.TAKEAWAY,
    "交通系": PaymentMethods.ICSF,
    "楽天Edy": PaymentMethods.EDY,
    "iD": PaymentMethods.ID,
    "QUICPay": PaymentMethods.QUICPAY,
    "PayPay": PaymentMethods.PAYPAY,
    "メルペイ": PaymentMethods.MERPAY,
    "支付宝 Alipay": PaymentMethods.ALIPAY,
    "au PAY": PaymentMethods.AU_PAY,
    "楽天ペイ（アプリ決済）": PaymentMethods.RAKUTEN_PAY,
    "d払い": PaymentMethods.D_BARAI,
    "微信支付 WeChat Pay": PaymentMethods.WECHAT,
    "ゆうちょPay": PaymentMethods.YUCHO_PAY,
}
PAYMENT_COLUMNS = ("決済", "クレジットカード")


class HanamaruUdonJPSpider(LocationCloudSpider):
    name = "hanamaru_udon_jp"
    item_attributes = {"brand": "はなまるうどん", "brand_wikidata": "Q11275674"}
    api_endpoint = "https://stores.hanamaruudon.com/hanamaru/api/proxy2/shop/list"
    website_formatter = "https://stores.hanamaruudon.com/hanamaru/spot/detail?code={}"

    def post_process_feature(self, item: Feature, source_feature: dict, **kwargs) -> Iterable[Feature]:
        category = source_feature["categories"][0]
        if category["code"] not in ("01", "02"):
            return  # the same tenant also lists sibling brands of the operator

        item["branch"] = source_feature["name"].removeprefix(category["name"] + " ")
        item["phone"] = f"+81 {source_feature.get('phone')}"

        apply_category(Categories.RESTAURANT, item)

        yield item

    def parse_detail_page(self, response: Response, item: Feature, source_feature: dict) -> Iterable[Feature]:
        start = response.text.index("spotDetail = ") + len("spotDetail = ")
        detail = json.JSONDecoder().raw_decode(response.text, start)[0]

        for column in detail["detailColumns"]:
            for flag in column.get("columns", {}).get("flag", []):
                if flag["value"] != "true":
                    continue
                if tag := FLAGS.get(flag["label"]):
                    apply_yes_no(tag, item, True)
                elif flag["label"] == "お子様メニュー":
                    item["extras"]["child"] = "yes"  # as in coco_ichibanya_jp
                elif column["name"] in PAYMENT_COLUMNS:
                    map_payment(item, flag["label"], PaymentMethods)
            for text in column.get("columns", {}).get("text", []):
                if text["label"] == "営業時間":
                    item["opening_hours"] = self.parse_hours(text["value"])

        yield item

    @staticmethod
    def parse_hours(value: str) -> OpeningHours:
        # e.g. "10:00-21:00", "【平日】10:00-21:00<br>【土】11:00-20:30<br>【日祝】11:00-15:30",
        # "【日～木】10:00-22:00<br>【金土】10:00-22:30" or "12:00-18:30<br>【木】休業"
        oh = OpeningHours()
        for line in re.split(r"<br\s*/?>", value):
            day_label, _, hours = line.strip().rpartition("】")
            day_label = day_label.removeprefix("【").replace("祝", "")
            days = DAYS_WEEKDAY if "平日" in day_label else [] if day_label else DAYS
            for first, last in re.findall(
                r"([月火水木金土日])(?:～([月火水木金土日]))?", day_label.replace("平日", "")
            ):
                days = days + (day_range(DAYS_JP[first], DAYS_JP[last]) if last else [DAYS_JP[first]])
            if hours == "休業":
                oh.set_closed(days)
            for start_time, end_time in re.findall(r"(\d+:\d+)-(\d+:\d+)", hours):
                oh.add_days_range(days, start_time, end_time)
        return oh
