## Summary

<!-- Briefly describe what this PR changes and why. -->

Fixes #

## Verification

```sh
node --check proxy/worker.js
node --check relay/relay.mjs
node --check site/assets/app.js
node --test
python3 -m unittest discover -s tests -v
```

## Checklist

- [ ] I have starred this repository (required by [`.github/workflows/star-check.yml`](.github/workflows/star-check.yml))
- [ ] Changes target `master` and stay focused on a single issue or improvement
- [ ] Offline JavaScript and Python tests pass cleanly
