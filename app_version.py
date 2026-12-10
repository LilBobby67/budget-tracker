"""Single source of truth for the app version. The release workflow rewrites this from the git tag."""

APP_VERSION = "1.0.0"
# True only in the separate test app (.github/workflows/test-apk.yml): it never offers a release.
TEST_BUILD = False
