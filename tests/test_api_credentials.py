"""Signed builds must not fall back to the sample Telegram API credentials of local.properties.sample.

Upstream 1838 only warns when they are missing. The fork stops a signed build (keystore.file set and
signing enabled) and keeps the warning for unsigned test builds. Checked end to end with Gradle
once (2026-12-19, throwaway worktree); this guards the source against a silent revert.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'buildSrc/src/main/kotlin/tgx/gradle/source/AppConfigurationSource.kt'


class ApiCredentialsTest(unittest.TestCase):
    def test_signed_build_with_sample_credentials_fails(self):
        text = SOURCE.read_text()
        check = text[text.index('if (apiId == sampleApiId || apiHash == sampleApiHash) {'):]
        check = check[:check.index('val sdkDir')]
        signed = check.index('if (!keystoreFilePath.isNullOrEmpty()) {')
        self.assertIn('fatal(', check[signed:check.index('}', signed)])
        self.assertLess(signed, check.index('.warn(message)'))
        self.assertIn('val sampleApiHash = defaults.getOrThrow("telegram.api_hash")', text)


if __name__ == '__main__':
    unittest.main()
