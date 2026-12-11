import json
import re
from typing import Iterable

from scrapy.http import Response

from locations.categories import Categories, Extras, apply_category, apply_yes_no
from locations.hours import DAYS, DAYS_JP, DAYS_WEEKDAY, OpeningHours
from locations.items import Feature
from locations.storefinders.location_cloud import LocationCloudSpider


class SanInGodoBankJPSpider(LocationCloudSpider):
    name = "san_in_godo_bank_jp"
    item_attributes = {
        "brand": "山陰合同銀行",
        "brand_wikidata": "Q11047543",
        "extras": {"brand:en": "San-in Godo Bank", "brand:ja": "山陰合同銀行"},
    }
    api_endpoint = "https://pkg.navitime.co.jp/gogin/api/proxy2/shop/list"
    additional_args = "&category=01.02.04.07.09"
    website_formatter = "https://pkg.navitime.co.jp/gogin/spot/detail?code={}"

    def post_process_feature(self, item: Feature, source_feature: dict, **kwargs) -> Iterable[Feature]:
        if not source_feature.get("categories"):
            return

        if phone := source_feature.get("phone"):
            item["phone"] = phone

        match source_feature["categories"][0]["code"]:
            case "01":
                apply_category(Categories.BANK, item)
                item["extras"]["atm"] = "yes"
            case "02":
                apply_category(Categories.ATM, item)
            case "04" | "07" | "09":
                apply_category(Categories.OFFICE_FINANCIAL, item)
            case _:
                return

        item["branch"] = source_feature.get("name", "")

        yield item

    def parse_detail_page(self, response: Response, item: Feature, source_feature: dict) -> Iterable[Feature]:
        start = response.text.index("spotDetail = ") + len("spotDetail = ")
        detail = json.JSONDecoder().raw_decode(response.text, start)[0]

        texts = {}
        for column in detail["detailColumns"]:
            for text in column["columns"].get("text", []):
                texts[text["label"]] = text["value"]
            for flag in column["columns"].get("flag", []):
                if flag["label"] == "障がい者用駐車場" and flag["value"] == "true":
                    apply_yes_no(Extras.PARKING_WHEELCHAIR, item, True)

        counter_hours = self.parse_counter_hours(
            texts.get("営業時間（店舗）", ""), texts.get("休業日", ""), texts.get("昼休業", "")
        )
        atm_hours = self.parse_day_lines(texts.get("営業時間（ATM）", ""))

        if source_feature["categories"][0]["code"] == "02":
            item["opening_hours"] = atm_hours
        else:
            item["opening_hours"] = counter_hours
            if source_feature["categories"][0]["code"] == "01":
                if texts.get("営業時間（ATM）", "").startswith("ATM設置なし"):
                    item["extras"]["atm"] = "no"
                elif atm := atm_hours.as_opening_hours():
                    item["extras"]["opening_hours:atm"] = atm

        yield item

    @staticmethod
    def parse_day_lines(value: str) -> OpeningHours:
        # e.g. "平日 08:45～19:00<br>土曜 09:00～17:00<br>日曜 09:00～17:00<br>祝日 09:00～17:00<br><font ...>※...</font>"
        oh = OpeningHours()
        for line in re.split(r"<br\s*/?>", value):
            line = line.replace("\u3000", " ").strip()
            if line.startswith("平日"):
                days = DAYS_WEEKDAY
            elif line[1:2] == "曜" and (day := DAYS_JP.get(line[:1])):
                days = [day]
            else:
                continue  # public holidays (祝日) and notes
            for start_time, end_time in re.findall(r"(\d{1,2}:\d{2})～(\d{1,2}:\d{2})", line):
                oh.add_days_range(days, start_time, end_time)
        return oh

    def parse_counter_hours(self, value: str, closed_days: str, lunch_break: str) -> OpeningHours:
        if not (times := re.match(r"(\d{1,2}:\d{2})～(\d{1,2}:\d{2})", value)):
            # Per day lines, e.g. "平日 09:00～16:30<br>土曜 10:00～16:00<br>日曜 10:00～16:00"
            return self.parse_day_lines(value)

        # One range for every day the branch is open, e.g. "09:00～15:00" with
        # closed days "土曜、日曜、祝日、12/31～1/3" and a lunch break "11:30～12:30"
        closed = [DAYS_JP[day] for day in re.findall(r"([月火水木金土日])曜", closed_days)]
        days = [day for day in DAYS if day not in closed]
        oh = OpeningHours()
        if lunch := re.match(r"(\d{1,2}:\d{2})～(\d{1,2}:\d{2})", lunch_break):
            oh.add_days_range(days, times.group(1), lunch.group(1))
            oh.add_days_range(days, lunch.group(2), times.group(2))
        else:
            oh.add_days_range(days, *times.groups())
        oh.set_closed(closed)
        return oh
