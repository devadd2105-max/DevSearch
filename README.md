# DevSearch

**Live:** [devadd2105-max.github.io/DevSearch/](https://devadd2105-max.github.io/DevSearch/)

Evidence search for cybersecurity research. Every result shows what kind of study it is,
where it was published and the abstract sentence closest to your search.

## Run it

1. Get a free API key at https://openalex.org/settings/api
2. In this folder:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
export OPENALEX_API_KEY="your-key" # Windows PowerShell: $env:OPENALEX_API_KEY="your-key"
python app.py
```

3. Open http://127.0.0.1:5000

In GitHub Codespaces, or with `TRUST_PROXY=1`, the rate limit uses the visitor's forwarded address.

Run the tests with `python -m unittest discover -s tests -t .`

Never put the key in the code or commit it to GitHub.

## How it works

1. Fetches up to 100 candidates from OpenAlex, limited to research-type records,
   including conference papers.
2. Drops retracted, non-cybersecurity and duplicate records (`labels.py`, `pipeline.py`).
3. Re-ranks them: 65% BM25 (written from scratch), 25% OpenAlex order, 10% citations,
   plus a small bonus for papers with an abstract.
4. Labels evidence type and publication status, and quotes one abstract sentence.

## Using it

- `Ctrl+K` (or `Cmd+K`) moves to the search box.
- Filters are kept in the address, so a filtered view can be reloaded or shared.

## Testing

- Unit and fuzz tests: `python -m unittest discover -s tests -t .` (includes 500 randomly damaged records)
- The server caches results for an hour, merges identical simultaneous searches and allows
  30 searches per visitor per minute.

## Measuring accuracy

```bash
python evaluate.py collect   # writes evaluation.csv (needs OPENALEX_API_KEY)
# Fill in the "relevant" and "label_correct" columns with y or n, judging each paper yourself.
python evaluate.py score
```

It compares the top 5 results of DevSearch's ranking with OpenAlex's own order for 10 searches.
Both use the same filtered papers, so the comparison measures the ranking only.

## Limits

- Labels come from keyword rules and can be wrong.
- OpenAlex cannot confirm peer review, and its retraction flags may be incomplete.
- The cybersecurity filter can miss relevant papers or let others through.
- The quoted sentence matches your words. It does not mean the paper supports your claim.
- Only the abstract is read, not the full paper.

## Roadmap

- [ ] Measure ranking quality on about 50 hand-labelled queries against OpenAlex's own order
- [ ] Semantic search with embeddings
- [ ] Trained study-type classifier to replace the keyword rules
- [ ] Claim checker: supports, disputes or unclear
- [ ] Deploy with a production server (the built-in Flask server is for local use)
