from typing import Iterable

from scrapy.http import Response

from locations.categories import Categories, apply_category
from locations.items import Feature
from locations.storefinders.canly import CanlySpider


class ZoffJPSpider(CanlySpider):
    name = "zoff_jp"
    item_attributes = {"brand": "ゾフ", "brand_wikidata": "Q11255932", "name": "ゾフ"}
    api_endpoint = "https://api.site.can-ly.com/v2/directories/162/shops/search"

    def post_process_item(self, item: Feature, response: Response, feature: dict) -> Iterable[Feature]:
        # Placeholder entries such as "（仮）Zoff ●●店" are templates, not stores
        if feature["openStatus"] != "IS_ALREADY_OPEN" or feature["nameKanji"].startswith("（仮）"):
            return
        if feature["nameKanji"].startswith("Zoff"):
            item["branch"] = feature["nameKanji"].removeprefix("Zoff").strip().removesuffix("店")
        item["website"] = f"https://www.zoff.co.jp/shop/store/{feature['storeCode']}"
        apply_category(Categories.SHOP_OPTICIAN, item)
        yield item
