from tests.html_elements import HtmlElements


def test_collects_start_tags_in_order_including_self_closing_tags_and_attributes():
    markup = '<section data-mode="first" data-mode="last"><input disabled/><br /><button></button></section>'

    assert HtmlElements(markup).elements == [
        ("section", {"data-mode": "last"}),
        ("input", {"disabled": None}),
        ("br", {}),
        ("button", {}),
    ]
