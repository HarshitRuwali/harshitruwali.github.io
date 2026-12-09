# harshitruwali.github.io

My website, hosted using GitHub Pages at [https://sp00fexpl01t.rocks/](https://sp00fexpl01t.rocks/)
(`CNAME`); `harshitruwali.github.io` redirects there.

Before pushing, run the SEO check (CI runs it too):

```sh
python3 tests/seo_check.py
```

It fails when the canonical URL, structured data, `robots.txt`, `sitemap.xml` or `llms.txt`
drift away from the domain in `CNAME`.
