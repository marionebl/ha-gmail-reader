import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location(
    "html_text", pathlib.Path(__file__).parents[1] / "custom_components/gmail_reader/html_text.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

HTML = (
    "<html><head><style>p{color:red}</style></head><body><table><tr><td>Bestellung 3078375605044468</td></tr>"
    '<tr><td><b>USB-C Kabel 2m</b></td></tr></table><p>Weiter</p>'
    '<a href="https://track.example/x?id=1">Paket verfolgen</a><a href="mailto:a@b">Mail</a>'
    '<a href="https://track.example/x?id=1">again</a></body></html>'
)


def test_text_and_links():
    text, links = mod.html_to_text(HTML)
    assert "USB-C Kabel 2m" in text
    assert "color:red" not in text
    assert links == [{"text": "Paket verfolgen", "url": "https://track.example/x?id=1"}]
