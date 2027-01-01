import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract_emails as ex


@pytest.mark.parametrize("url", [
    "https://www.netflix.com/title/123",
    "https://dropbox.com/s/abc",
    "https://wix.com/website",
])
def test_domains_ending_in_x_are_not_x_profiles(url):
    assert ex.extract_twitter(url) == ""


@pytest.mark.parametrize("text", [
    "https://x.com/creator",
    "www.twitter.com/creator",
    "https://mobile.twitter.com/creator",
    "netflix.com/title/1 then x.com/creator",
    "https://twitter.com/intent/tweet and https://x.com/creator",
])
def test_real_x_profiles_are_found(text):
    assert ex.extract_twitter(text) == "https://x.com/creator"


def test_post_and_share_links_are_skipped():
    assert ex.extract_instagram(
        "https://instagram.com/p/Cxyz https://instagram.com/creator"
    ) == "https://instagram.com/creator"
    assert ex.extract_facebook(
        "https://facebook.com/sharer/x https://facebook.com/creator"
    ) == "https://facebook.com/creator"


@pytest.mark.parametrize("url", ["https://wx.com/shop", "https://www.wework.com/in"])
def test_website_starting_with_w_is_kept(url):
    assert ex.extract_website(url) == url


def test_social_links_are_not_websites():
    assert ex.extract_website("https://www.instagram.com/creator") == ""
