import json
from typing import Any
from urllib.parse import parse_qs, urlparse

from scrapy.http import Response
from scrapy.spiders import SitemapSpider

from locations.categories import Categories, apply_category
from locations.hours import DAYS_FULL, OpeningHours
from locations.items import Feature

# Overseas departments use their own ISO country codes.
OVERSEAS_POSTCODE_COUNTRIES = {"971": "GP", "972": "MQ", "973": "GF", "974": "RE", "976": "YT"}


class AcuitisFRSpider(SitemapSpider):
    name = "acuitis_fr"
    item_attributes = {"brand": "Acuitis", "brand_wikidata": "Q123571368", "name": "Acuitis"}
    sitemap_urls = ["https://fr.acuitis.com/sitemap_articles_1.xml"]
    sitemap_rules = [(r"/blogs/nos-boutiques/[^/]+$", "parse")]

    def parse(self, response: Response, **kwargs: Any) -> Any:
        hero = response.xpath('//section[@class="gw-store-hero"]')
        if not hero:
            return

        item = Feature()
        item["ref"] = item["website"] = response.url
        item["branch"] = (
            hero.xpath('normalize-space(.//*[contains(@class, "gw-store-hero__title")])').get().removeprefix("Acuitis ")
        )

        address_lines = [
            line.strip()
            for line in hero.xpath(
                './/div[@class="gw-store-hero__text"]/div[@class="metafield-rich_text_field"]/p//text()'
            ).getall()
            if line.strip()
        ]
        if address_lines:
            item["addr_full"] = ", ".join(address_lines)
            postcode, _, city = address_lines[-1].partition(" ")
            if postcode.isdigit():
                item["postcode"] = postcode
                item["city"] = city
                item["country"] = OVERSEAS_POSTCODE_COUNTRIES.get(postcode[:3], "FR")
            item["street_address"] = ", ".join(address_lines[:-1])

        if directions := hero.xpath('.//a[contains(@href, "google.com/maps/dir/")]/@href').get():
            if destination := parse_qs(urlparse(directions).query).get("destination"):
                item["lat"], item["lon"] = destination[0].split(",")

        item["phone"] = hero.xpath('.//a[contains(@href, "tel:")]/@href').get()

        if hours_json := response.xpath('//script[starts-with(@id, "StoreHoursData")]/text()').get():
            standard = json.loads(hours_json).get("standard") or {}
            item["opening_hours"] = OpeningHours()
            for day in DAYS_FULL:
                ranges = standard.get(day.lower())
                if not ranges:
                    item["opening_hours"].set_closed(day)
                    continue
                for time_range in ranges:
                    start, end = time_range.split("-")
                    item["opening_hours"].add_range(day, start, end)

        # Most stores have one page for the optician and one for the hearing aid shop.
        if response.url.endswith("-audition"):
            apply_category(Categories.SHOP_HEARING_AIDS, item)
        else:
            apply_category(Categories.SHOP_OPTICIAN, item)
        yield item
