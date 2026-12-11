import json
import re
from typing import Iterable

from scrapy.http import Response

from locations.categories import Categories, apply_category
from locations.hours import DAYS, DAYS_JP, DAYS_WEEKDAY, OpeningHours
from locations.items import Feature
from locations.storefinders.location_cloud import LocationCloudSpider


class SanJuSanBankJPSpider(LocationCloudSpider):
    name = "san_ju_san_bank_jp"
    item_attributes = {
        "brand": "三十三銀行",
        "brand_wikidata": "Q106781309",
        "extras": {"brand:en": "San ju San Bank", "brand:ja": "三十三銀行"},
    }
    api_endpoint = "https://pkg.navitime.co.jp/33bank/api/proxy2/shop/list"
    additional_args = "&category=01.02.04"
    website_formatter = "https://pkg.navitime.co.jp/33bank/spot/detail?code={}"

    def post_process_feature(self, item: Feature, source_feature: dict, **kwargs) -> Iterable[Feature]:
        if not source_feature.get("categories"):
            return

        if phone := source_feature.get("phone"):
            item["phone"] = phone

        match source_feature["categories"][0]["code"]:
            case "01":
                if (item.get("addr_full") or "").endswith("内）"):
                    # Branch run from another branch's office, which is already emitted.
                    return
                apply_category(Categories.BANK, item)
                item["extras"]["atm"] = "yes"
            case "02":
                apply_category(Categories.OFFICE_FINANCIAL, item)
            case "04":
                apply_category(Categories.ATM, item)
            case _:
                return

        item["branch"] = source_feature.get("name", "")

        yield item

    def parse_detail_page(self, response: Response, item: Feature, source_feature: dict) -> Iterable[Feature]:
        start = response.text.index("spotDetail = ") + len("spotDetail = ")
        detail = json.JSONDecoder().raw_decode(response.text, start)[0]

        counter_hours = OpeningHours()
        atm_hours = OpeningHours()
        for column in detail["detailColumns"]:
            for text in column["columns"].get("text", []):
                if text["label"] == "営業時間":
                    self.parse_hours(counter_hours, text["value"])
                elif text["label"] == "ATM利用時間":
                    self.parse_hours(atm_hours, text["value"])

        if source_feature["categories"][0]["code"] == "04":
            item["opening_hours"] = atm_hours
        else:
            item["opening_hours"] = counter_hours
            # Loan offices (02) list the ATM hours of the branch next door
            if source_feature["categories"][0]["code"] == "01" and (atm := atm_hours.as_opening_hours()):
                item["extras"]["opening_hours:atm"] = atm

        yield item

    @staticmethod
    def parse_hours(oh: OpeningHours, value: str) -> None:
        # e.g. "平日：7:00～21:00<br>土曜：-<br>日祝：-", "火曜～金曜：8:30～21:00",
        # "月・水・金・土日祝日：休業" or "平日　9：00～17：00（水曜定休）"
        for line in re.split(r"<br\s*/?>", value.replace("：", ":")):
            line = line.strip()
            if line.startswith(("※", "＜")):
                break
            label = re.match(r"[^\d:\-－]*", line).group().replace("祝日", "").replace("祝", "")
            days = DAYS_WEEKDAY if "平日" in label else []
            for first, last in re.findall(
                r"([月火水木金土日])(?:曜)?(?:～([月火水木金土日]))?", label.replace("平日", "")
            ):
                days = days + (
                    DAYS[DAYS.index(DAYS_JP[first]) : DAYS.index(DAYS_JP[last]) + 1] if last else [DAYS_JP[first]]
                )
            if closed := re.search(r"（([月火水木金土日])曜定休）", line):
                days = [day for day in days if day != DAYS_JP[closed.group(1)]]
            hours = line.split("（")[0]
            if times := re.findall(r"(\d+:\d+)[～\-](\d+:\d+)", hours):
                for start_time, end_time in times:
                    oh.add_days_range(days, start_time, end_time)
            elif "休業" in hours or re.search(r":\s*[\-－]$", hours):
                oh.set_closed(days)
