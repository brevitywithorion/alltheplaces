from typing import Iterable

from scrapy.http import Response

from locations.categories import Categories, apply_category
from locations.items import Feature
from locations.storefinders.canly import CanlySpider


class AmiyakiTeiJPSpider(CanlySpider):
    name = "amiyaki_tei_jp"
    item_attributes = {"brand": "あみやき亭", "brand_wikidata": "Q11258392", "name": "あみやき亭"}
    api_endpoint = "https://api.site.can-ly.com/v2/directories/136/shops/search"

    def post_process_item(self, item: Feature, response: Response, feature: dict) -> Iterable[Feature]:
        # The directory also lists the company's other restaurant brands
        if feature["brand"]["name"] != "あみやき亭" or feature["openStatus"] != "IS_ALREADY_OPEN":
            return
        item["branch"] = feature["nameKanji"].removeprefix("あみやき亭").strip().removesuffix("店")
        item["website"] = f"https://shop.amiyakitei.co.jp/detail/{feature['storeCode']}/"
        apply_category(Categories.RESTAURANT, item)
        item["extras"]["cuisine"] = "yakiniku"
        yield item
