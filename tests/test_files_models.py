"""Settings of a scraper that reads a data file (app/models.py): what is accepted, what is refused, and what is said."""

import pytest
from pydantic import ValidationError

from app.models import InspectRequest, ScraperConfig

ID = "0123456789abcdef0123456789abcdef"


def make(**settings):
    return ScraperConfig(**{"name": "Permits", "mode": "file", "file_id": ID, **settings})


def refusal(**settings) -> str:
    with pytest.raises(ValidationError) as caught:
        make(**settings)
    return caught.value.errors()[0]["msg"]


def test_a_scraper_can_read_an_uploaded_file_or_a_web_address():
    assert make().file_id == ID
    remote = ScraperConfig(name="Remote", mode="file", start_url="https://data.city.test/permits.csv")
    assert remote.file_id == "" and remote.start_url.endswith("permits.csv")


def test_the_defaults_are_the_safe_ones():
    settings = make()
    assert (settings.file_dedupe, settings.file_row_limit, settings.file_header, settings.file_skip_rows) == (
        "exact", 100_000, "auto", None)
    assert settings.file_columns == [] and settings.file_filters == [] and not settings.file_ocr
    assert settings.obey_robots is True


@pytest.mark.parametrize("settings, words", [
    ({"file_id": ""}, "not both"),
    ({"file_id": ID, "start_url": "https://x.test/a.csv"}, "not both"),
    ({"file_id": "short"}, "isn't an uploaded file"),
    ({"file_id": "../../etc/passwd"}, "isn't an uploaded file"),
    ({"file_id": ID.upper()}, "isn't an uploaded file"),
    ({"detail_depth": 1}, "Detail pages"),
    ({"detail_link_selector": "a.more"}, "Detail pages"),
    ({"file_columns": [{"source": "a", "name": "x"}, {"source": "b", "name": "x"}]}, "different name"),
    ({"file_columns": [{"source": "a", "name": "x"}, {"source": "a", "name": "y"}]}, "listed twice"),
    ({"file_columns": [{"source": "a", "name": "x", "include": False}]}, "at least one column"),
    ({"file_dedupe": "key"}, "identify a duplicate"),
    ({"file_dedupe": "key", "file_dedupe_keys": ["id"], "file_columns": [{"source": "a", "name": "x"}]}, "you keep"),
    ({"file_columns": [{"source": "a", "name": "x"}],
      "file_filters": [{"column": "a", "op": "equals", "value": "1"}]}, "no column called 'a'"),  # filters use the new names
    ({"file_columns": [{"source": "a", "name": "x"}], "file_filters": [{"column": "x", "op": "gt", "value": "abc"}]},
     "number"),
    ({"file_ocr": True, "file_pdf_mode": "tables"}, "OCR reads text lines"),
    ({"file_encoding": "klingon"}, "not an encoding"),
    ({"file_delimiter": '"'}, "can't be a quote"),
    ({"file_delimiter": "\n"}, "can't be a quote"),
    ({"file_delimiter": ";;"}, "at most 1 character"),
    ({"file_ocr_language": "../x"}, "language code"),
    ({"file_skip_rows": -1}, "greater than or equal to 0"),
    ({"file_skip_rows": 10_001}, "less than or equal to"),
    ({"file_row_limit": 0}, "greater than or equal to 1"),
    ({"file_row_limit": 50_000_001}, "less than or equal to"),
    ({"file_header": "maybe"}, "'auto', 'yes' or 'no'"),
    ({"file_pdf_mode": "everything"}, "'tables' or 'text'"),
    ({"file_dedupe": "fuzzy"}, "'none', 'exact' or 'key'"),
])
def test_settings_that_make_no_sense_are_refused_with_a_reason(settings, words):
    assert words in refusal(**settings)


def test_the_filters_of_a_scraper_that_keeps_every_column_use_the_files_own_names_when_they_are_known_later():
    """Before the person has chosen columns the names are not known yet: such a filter is accepted here and checked
    against the real columns when the file is read."""
    settings = make(file_filters=[{"column": "city", "op": "equals", "value": "Amman"}], file_columns=[])
    assert settings.file_filters[0].column == "city"


def test_a_good_set_of_choices_is_accepted():
    settings = make(file_columns=[{"source": "permit_id", "name": "Permit"}, {"source": "value", "name": "Value"},
                                  {"source": "note", "name": "note", "include": False}],
                    file_filters=[{"column": "Value", "op": "gt", "value": "1000"},
                                  {"column": "Permit", "op": "starts_with", "value": "P-"}],
                    file_dedupe="key", file_dedupe_keys=["Permit"], file_row_limit=500, file_sheet="Permits",
                    file_encoding="windows-1256", file_delimiter=";", file_header="yes", file_skip_rows=2,
                    file_item_path="results", file_pdf_mode="text", file_ocr=True, file_ocr_language="ara+eng",
                    file_pages="1-3,7")
    assert [c.name for c in settings.file_columns if c.include] == ["Permit", "Value"]


def test_a_stored_scraper_is_never_refused_for_a_setting_that_used_to_be_fine():
    """A scraper saved before (or on another computer) must still load, even if, say, its encoding name is no longer
    known: it is the run that explains the problem."""
    settings = ScraperConfig.model_validate({"name": "Old", "mode": "file", "file_id": ID, "file_encoding": "klingon"},
                                            context={"stored": True})
    assert settings.file_encoding == "klingon"


def test_other_kinds_of_scraper_still_need_a_web_address():
    for mode in ("http", "browser", "api"):
        with pytest.raises(ValidationError) as caught:
            ScraperConfig(name="x", mode=mode, start_url="")
        assert "Enter a full address starting with http:// or https://" in caught.value.errors()[0]["msg"]


def test_the_preview_request_is_always_a_file_request():
    request = InspectRequest(file_id=ID)
    assert request.mode == "file" and request.file_id == ID
    with pytest.raises(ValidationError):
        InspectRequest(file_id=ID, mode="http")


def test_a_login_helper_works_for_a_remote_file_and_its_values_are_checked_like_any_others():
    settings = ScraperConfig(name="Remote", mode="file", start_url="https://data.city.test/permits.csv",
                             api_auth_type="api_key_header", api_auth_name="X-Api-Key", api_headers={"X-Api-Key": "k"},
                             api_params={"year": "2026"})
    assert settings.api_headers == {"X-Api-Key": "k"}
    with pytest.raises(ValidationError):
        ScraperConfig(name="Remote", mode="file", start_url="https://data.city.test/a.csv",
                      api_headers={"Bad Header Name": "x"})


@pytest.mark.parametrize("delimiter", ["\t", " ", ";", "|", ",", "~"])
def test_a_tab_or_a_space_is_a_real_separator_and_is_not_trimmed_away(delimiter):
    assert make(file_delimiter=delimiter).file_delimiter == delimiter


def test_sheet_and_zip_member_names_are_kept_exactly_as_chosen():
    settings = make(file_sheet=" Data ", file_member="folder/my file .csv", file_item_path=" results ")
    assert (settings.file_sheet, settings.file_member, settings.file_item_path) == (" Data ", "folder/my file .csv", " results ")
    assert make(name="  Permits  ").name == "Permits", "other text is still trimmed"
