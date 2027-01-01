## Summary

<!-- What changed and why? Link an issue if one exists. -->

## Type of change

- [ ] Bug fix
- [ ] Feature
- [ ] Documentation
- [ ] Tests or evaluation
- [ ] Repository maintenance

## Checklist

- [ ] `make check` passes (ruff, compile, JS syntax, innerHTML guard, pytest)
- [ ] Scores are still computed in code, never by an LLM
- [ ] No audio, transcripts, API keys or personal data are stored or committed
- [ ] Rule-based fallback still works without an API key
- [ ] User-facing text is rendered with `textContent`, never `innerHTML`
- [ ] `RESULTS.md` only changes when regenerated from a real run, with simulated vs real clearly labelled
- [ ] README capability notes are updated if behaviour or evidence changed
- [ ] Screenshots were regenerated if the UI changed
