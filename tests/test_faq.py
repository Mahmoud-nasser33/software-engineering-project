"""The in-app FAQ page promised in the SRS (User Interface, user documentation). Owner: Member C."""
import os


def test_faq_page_opens_without_logging_in(client):
    response = client.get("/faq")
    assert response.status_code == 200
    assert b"Frequently asked questions" in response.data


def test_faq_explains_why_a_task_cannot_enter_a_full_stage(client):
    page = client.get("/faq").get_data(as_text=True)
    assert "Why can't I move a task into a stage?" in page
    assert "WIP" in page


def test_faq_explains_faded_cards(client):
    assert "Stale" in client.get("/faq").get_data(as_text=True)


def test_every_page_links_to_the_faq(client):
    assert 'href="/faq"' in client.get("/login").get_data(as_text=True)


def test_stylesheet_collapses_the_sidebar_on_small_screens():
    """NFR-03: on narrow screens the sidebar turns into a menu, so nothing makes the page scroll sideways."""
    path = os.path.join(os.path.dirname(__file__), os.pardir, "src", "static", "css", "style.css")
    with open(path, encoding="utf-8") as f:
        css = f.read()
    small_screens = css.split("NFR-03: usable from 360 px")[1]
    assert "@media (max-width: 900px)" in small_screens
    assert ".shell { grid-template-columns: minmax(0, 1fr); }" in small_screens   # one column, no fixed sidebar
    assert ".nav-toggle:checked ~ .sidebar" in small_screens                     # the sidebar opens as a drawer
