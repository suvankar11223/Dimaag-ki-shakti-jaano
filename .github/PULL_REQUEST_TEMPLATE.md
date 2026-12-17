## Summary

Describe the change, root cause (if fixing an issue), and operational impact.

## Checklist

- [ ] `ruff check .` and `ruff format --check .` pass
- [ ] `mypy app tests scripts` passes
- [ ] `pytest` unit and integration tests pass
- [ ] No secrets, tokens, or `.env` files committed
- [ ] `Mental_Health_Model.pkl` compatibility with `scikit-learn==1.6.1` preserved
- [ ] Documentation and `DEPLOYMENT_STATE.md` updated if architecture/ops changed
