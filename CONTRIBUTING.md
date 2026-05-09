# Contributing to MCP Diagnostic Server

Thank you for your interest in contributing! This document outlines how to contribute to the project.

## Getting Started

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/mcp-testing-server.git
   cd mcp-testing-server
   ```
3. **Create a branch** for your changes:
   ```bash
   git checkout -b feature/your-feature-name
   ```
4. **Set up local development** environment:
   ```bash
   # Windows
   setup.bat
   
   # Linux/macOS
   ./setup.sh
   ```

## Development Workflow

### Before Making Changes

- Check existing [issues](https://github.com/jhammonds/mcp-testing-server/issues) and [PRs](https://github.com/jhammonds/mcp-testing-server/pulls)
- For major changes, open an issue first to discuss
- Install pre-commit hooks (required for notebook cleanup before commits):
   ```bash
   pip install pre-commit
   pre-commit install
   ```

### Making Changes

1. **Code style** - Follow PEP 8 guidelines
2. **Add tests** - Include tests for new features
3. **Update documentation** - Update README, QUICKSTART, or code comments as needed
4. **Test locally**:
   ```bash
   source venv/bin/activate
   python src/server.py  # In one terminal
   python test_client.py # In another terminal
   ```

### Commit Guidelines

- Write clear, descriptive commit messages
- Reference issues: `Fixes #123` or `Closes #456`
- Keep commits focused on a single change

Example:
```
Add streaming_response diagnostic tool

- Implements chunked response delivery with configurable delays
- Tests for various chunk sizes and delays
- Updates API documentation

Fixes #42
```

### Testing

Before submitting a PR, ensure:

1. **Local tests pass**:
   ```bash
   python test_client.py
   ```

2. **Docker builds**:
   ```bash
   docker build -t mcp-diagnostic-server:latest .
   ```

3. **Code lint** (if available):
   ```bash
   flake8 src/ test_client.py
   ```

## Pull Request Process

1. **Update documentation** if needed (README.md, QUICKSTART.md, code comments)
2. **Create PR** with a clear title and description
3. **Link related issues** - Use `Fixes #123` in PR description
4. **Wait for CI/CD** - GitHub Actions will automatically test your changes
5. **Address feedback** - Respond to review comments

### PR Title Format

```
[TYPE] Brief description

Types:
- [Feature] New diagnostic tool or capability
- [Fix] Bug fix
- [Docs] Documentation update
- [Refactor] Code refactoring without behavior change
- [Test] Test additions or improvements
- [Chore] Dependencies, config, CI/CD
```

Example:
```
[Feature] Add custom response pattern support to large_payload tool
```

## Adding New Diagnostic Tools

To add a new tool to the server:

1. **Add tool function** in `src/server.py`:
   ```python
   @app.post("/tools/my_tool")
   async def my_tool(request: MyToolRequest, authorization: Optional[str] = Header(None)):
       # Validate API key
       if not _validate_api_key(authorization):
           raise HTTPException(status_code=401, detail="Invalid or missing API key")
       
       # Tool logic
       result = {
           "status": "success",
           "tool": "my_tool",
           # ... results
       }
       
       _log_request("my_tool", request.dict(), result)
       return result
   ```

2. **Define request model** at top of file:
   ```python
   class MyToolRequest(BaseModel):
       param1: str
       param2: Optional[int] = None
   ```

3. **Add to test client** in `test_client.py`:
   ```python
   async def test_my_tool():
       result = await make_request("POST", "/tools/my_tool", {"param1": "value"})
       assert result.get("status") == "success"
   ```

4. **Update documentation** in README.md

## Reporting Issues

Use GitHub Issues to report bugs or request features:

- **Bug**: Include steps to reproduce, expected behavior, actual behavior
- **Feature**: Describe use case and expected behavior
- **Question**: Ask in Discussions or Issues

### Bug Report Template

```
**Description**
Brief description of the bug

**Steps to Reproduce**
1. ...
2. ...
3. ...

**Expected Behavior**
What should happen

**Actual Behavior**
What actually happens

**Environment**
- OS: Windows/macOS/Linux
- Python version: 3.12.x
- Docker version: (if relevant)

**Logs**
```
Error output or logs
```
```

## Code Review

All PRs are reviewed for:

- **Correctness** - Does the code do what it's supposed to?
- **Quality** - Is the code clear, maintainable, and efficient?
- **Tests** - Are changes adequately tested?
- **Documentation** - Are changes documented?
- **Security** - Are there any security concerns?

## Questions?

- Check [README.md](README.md) and [QUICKSTART.md](QUICKSTART.md)
- Open a [Discussion](https://github.com/jhammonds/mcp-testing-server/discussions)
- Reach out to project maintainers

## License

By contributing, you agree that your contributions will be licensed under the MIT License.

---

Thank you for contributing! 🙌
