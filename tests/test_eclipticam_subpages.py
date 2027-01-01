"""Tests for /astro/eclipticam subpages:
- /astro/eclipticam (redirects to the hub's camera cards)
- /astro/hardware (the machines behind the cameras)
- /astro/eclipticam/v3w (v3w wide view)
- /astro/eclipticam/hq16 (hq16 narrow view)
- /astro/eclipticam/history (history of the cameras)
"""

import pytest


class TestEclipticamSubpages:
    def test_eclipticam_itself_redirects_to_the_cameras(self, mywebsite, make_event, make_context):
        """eclipticam is a Pi, not a camera: no page of its own (2027-01-01)."""
        resp = mywebsite.lambda_handler(make_event("/astro/eclipticam"), make_context())
        assert resp["statusCode"] == 302
        assert resp["headers"]["Location"] == "/astro#cameras"

    @pytest.mark.parametrize("old,new", [
        ("/astro/eclipticam/", "/astro#cameras"),
        ("/astro/eclipticam/night/2026-12-26", "/astro/eclipticam/v3w/night/2026-12-26"),
        ("/astro/eclipticam/night/2026-12-26/player", "/astro/eclipticam/v3w/night/2026-12-26/player"),
        ("/astro/eclipticam/week/2026-12-21", "/astro/eclipticam/v3w/week/2026-12-21"),
        ("/astro/eclipticam/month/2026-12", "/astro/eclipticam/v3w/month/2026-12"),
        ("/astro/eclipticam/all", "/astro/eclipticam/v3w/all"),
        ("/astro/eclipticam/nights", "/astro/eclipticam/v3w/nights"),
    ])
    def test_old_joint_links_go_to_the_wide_camera(self, mywebsite, make_event, make_context, old, new):
        resp = mywebsite.lambda_handler(make_event(old), make_context())
        assert (resp["statusCode"], resp["headers"]["Location"]) == (302, new)

    def test_night_page_is_one_camera_with_links_across(self, mywebsite):
        from routes.astro import render_astro_camera_page, camera_path
        assert camera_path("eclipticam") == "eclipticam/v3w"
        assert camera_path("astrocam") == "astrocam"
        body = render_astro_camera_page(
            theme_css_js="", title="Ecliptic Camera, narrow", camera="eclipticam-hq16",
            night="2026-12-26", sections=[], nights=["2026-12-26"], is_dashboard=False,
            same_night=[("eclipticam", "Wide camera"), ("eclipticam-hq16", "Narrow camera")])
        assert 'href="/astro/eclipticam/v3w/night/2026-12-26">Wide camera' in body
        assert 'href="/astro/eclipticam/hq16/night/2026-12-26/player"' in body
        assert "/astro/eclipticam/night/" not in body

    def test_hub_links_to_the_four_cameras_not_the_host(self, mywebsite, make_event, make_context):
        body = mywebsite.lambda_handler(make_event("/astro"), make_context())["body"]
        assert 'id="cameras"' in body
        for path in ("astrocam", "firstscope", "eclipticam/v3w", "eclipticam/hq16", "hardware"):
            assert f'href="/astro/{path}"' in body
        assert 'href="/astro/eclipticam"' not in body

    def test_hardware_page(self, mywebsite, make_event, make_context):
        resp = mywebsite.lambda_handler(make_event("/astro/hardware"), make_context())
        assert resp["statusCode"] == 200
        for text in ("Overly Curious", "Raspberry Pi 5", "Pixel 6a", "6 TB", "Ethernet"):
            assert text in resp["body"]
        assert "192.168" not in resp["body"]

    def test_eclipticam_v3w_page(self, mywebsite, make_event, make_context):
        resp = mywebsite.lambda_handler(make_event("/astro/eclipticam/v3w"), make_context())
        assert resp["statusCode"] == 200
        body = resp["body"]
        assert "Ecliptic Camera, wide" in body
        assert "Sony IMX708" in body
        assert "4608 &times; 2592" in body
        assert "105.4 arcsec/photosite" in body
        # Subnav links to sibling pages
        assert 'href="/astro/eclipticam"' not in body
        assert 'href="/astro/eclipticam/hq16"' in body
        assert 'href="/astro/eclipticam/history"' in body
        # Backlink skips the redirect-only host page
        assert '&larr; Astro' in body

    def test_eclipticam_hq16_page(self, mywebsite, make_event, make_context):
        resp = mywebsite.lambda_handler(make_event("/astro/eclipticam/hq16"), make_context())
        assert resp["statusCode"] == 200
        body = resp["body"]
        assert "Ecliptic Camera, narrow" in body
        assert "Sony IMX477" in body
        assert "16 mm C-mount" in body
        assert "19.9 arcsec per photosite" in body
        assert "22.41&deg; horizontal" in body
        # Subnav links to sibling pages
        assert 'href="/astro/eclipticam"' not in body
        assert 'href="/astro/eclipticam/v3w"' in body
        assert 'href="/astro/eclipticam/history"' in body
        # Backlink skips the redirect-only host page
        assert '&larr; Astro' in body

    def test_eclipticam_history_page(self, mywebsite, make_event, make_context):
        resp = mywebsite.lambda_handler(make_event("/astro/eclipticam/history"), make_context())
        assert resp["statusCode"] == 200
        body = resp["body"]
        assert "History of the Cameras" in body
        assert "Era 1: The Original v1 Camera" in body
        assert "OV5647" in body
        assert "Era 2: The v3 Wide Camera" in body
        assert "IMX708" in body
        assert "Era 3: Dual-Camera Rig with the HQ 16 mm" in body
        assert "IMX477" in body
        assert "Hardware Comparison" in body
        assert "The Old Rig: with the v1 Camera" in body
        assert "The New Rig: with the 16 mm Big Lens" in body
        assert "blue accent ring" in body
        # Subnav links to sibling pages
        assert 'href="/astro/eclipticam"' not in body
        assert 'href="/astro/eclipticam/v3w"' in body
        assert 'href="/astro/eclipticam/hq16"' in body
        # Backlink skips the redirect-only host page
        assert '&larr; Astro' in body

    def test_eclipticam_rig_photo_config(self):
        from routes.astro import CAMERA_PHOTOS, render_eclipticam_history_page
        assert CAMERA_PHOTOS["eclipticam"]["key"] == "site/eclipticam-rig-20261014.jpg"
        html = render_eclipticam_history_page(
            theme_css_js="", title="Test",
            rig_old_url="https://example.com/old.jpg",
            rig_new_url="https://example.com/new.jpg")
        assert 'src="https://example.com/old.jpg"' in html
        assert 'src="https://example.com/new.jpg"' in html
        assert "The Old Rig: with the v1 Camera" in html
        assert "The New Rig: with the 16 mm Big Lens" in html
        assert "rig-grid" in html
        assert "blue accent ring" in html
