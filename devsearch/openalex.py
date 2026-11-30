"""Client for the OpenAlex scholarly database."""
import requests

API_URL = "https://api.openalex.org/works"
ALLOWED_TYPES = "article|conference-paper|review|preprint|dissertation|report|book-chapter"
# Ask only for the fields DevSearch reads. Full records are many times larger and slower.
FIELDS = ("id,doi,title,type,is_retracted,is_paratext,publication_year,cited_by_count,"
          "primary_location,locations,authorships,topics,abstract_inverted_index")
# One session reuses the connection instead of opening a new one for every search.
SESSION = requests.Session()


class SearchError(Exception):
    """An error whose message is safe to show to the user."""


def fetch_works(query, api_key=None, per_page=100, session=SESSION):
    params = {
        "search": query,
        "filter": f"is_retracted:false,type:{ALLOWED_TYPES}",
        "per_page": per_page,
        "select": FIELDS,
    }
    if api_key:
        params["api_key"] = api_key
    # Error messages never include the request URL, because it contains the key.
    try:
        response = session.get(API_URL, params=params, timeout=15)
    except requests.RequestException:
        raise SearchError("Could not reach OpenAlex. Check your connection and try again.") from None
    if response.status_code == 429 and not api_key:
        raise SearchError("OpenAlex refused a search without a key. Set OPENALEX_API_KEY and restart DevSearch.")
    if response.status_code == 429:
        raise SearchError("The daily OpenAlex allowance is used up. Try again tomorrow.")
    if response.status_code in (401, 403):
        raise SearchError("OpenAlex rejected the API key. Check OPENALEX_API_KEY.")
    if response.status_code != 200:
        raise SearchError(f"OpenAlex returned an error (status {response.status_code}).")
    try:
        return response.json()["results"]
    except (ValueError, KeyError):
        raise SearchError("OpenAlex sent a reply DevSearch could not read.") from None
