# app/data

`ro_words.tsv` maps a Romanian word written without diacritics to its dominant diacritic form (`esti` → `ești`), for `app/pipeline/diacritics.py`. It is built by `tools/build_ro_words.py`.

It is derived from [FrequencyWords](https://github.com/hermitdave/FrequencyWords) by Hermit Dave (`content/2018/ro/ro_full.txt`, from OpenSubtitles 2018). It is licensed **CC-BY-SA-4.0**, like its source. The rest of the repository is MIT.
