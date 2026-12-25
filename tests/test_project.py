from pathlib import Path
import json
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MSBUILD_NS = {"m": "http://schemas.microsoft.com/developer/msbuild/2003"}
MANIFEST_NS = {"m": "http://schemas.microsoft.com/appx/manifest/foundation/windows10"}
UAP_NS = {"uap": "http://schemas.microsoft.com/appx/manifest/uap/windows10"}
MP_NS = {"mp": "http://schemas.microsoft.com/appx/2014/phone/manifest"}


class ProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = ET.parse(ROOT / "src/YouTubeClient/YouTubeClient.csproj").getroot()
        cls.manifest = ET.parse(ROOT / "src/YouTubeClient/Package.appxmanifest").getroot()

    def test_target_and_minimum_are_15063(self):
        self.assertEqual(
            self.project.findtext("m:PropertyGroup/m:TargetPlatformVersion", namespaces=MSBUILD_NS),
            "10.0.15063.0",
        )
        self.assertEqual(
            self.project.findtext("m:PropertyGroup/m:TargetPlatformMinVersion", namespaces=MSBUILD_NS),
            "10.0.15063.0",
        )

    def test_debug_and_release_are_native_arm(self):
        groups = self.project.findall("m:PropertyGroup", MSBUILD_NS)
        for configuration in ("Debug", "Release"):
            condition = f"'$(Configuration)|$(Platform)' == '{configuration}|ARM'"
            matches = [group for group in groups if group.attrib.get("Condition") == condition]
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].findtext("m:PlatformTarget", namespaces=MSBUILD_NS), "ARM")
            self.assertEqual(
                matches[0].findtext("m:UseDotNetNativeToolchain", namespaces=MSBUILD_NS),
                "true",
            )

    def test_arm_aot_runtime_is_declared(self):
        project = json.loads((ROOT / "src/YouTubeClient/project.json").read_text(encoding="utf-8"))
        self.assertIn("win10-arm-aot", project["runtimes"])

    def test_manifest_targets_windows_mobile_15063(self):
        family = self.manifest.find(".//m:TargetDeviceFamily", MANIFEST_NS)
        self.assertIsNotNone(family)
        self.assertEqual(family.attrib["Name"], "Windows.Mobile")
        self.assertEqual(family.attrib["MinVersion"], "10.0.15063.0")
        self.assertEqual(family.attrib["MaxVersionTested"], "10.0.15063.0")

    def test_package_version_is_1_3(self):
        identity = self.manifest.find("m:Identity", MANIFEST_NS)
        self.assertIsNotNone(identity)
        self.assertEqual(identity.attrib["Version"], "1.3.0.0")

    def test_phone_identity_and_runtime_directives_use_expected_namespaces(self):
        phone_identity = self.manifest.find("mp:PhoneIdentity", MP_NS)
        self.assertIsNotNone(phone_identity)
        identity = self.manifest.find("m:Identity", MANIFEST_NS)
        self.assertEqual(phone_identity.attrib["PhoneProductId"], identity.attrib["Name"])
        directives = ET.parse(ROOT / "src/YouTubeClient/Properties/Default.rd.xml").getroot()
        self.assertEqual(directives.tag, "{http://schemas.microsoft.com/netfx/2013/01/metadata}Directives")

    def test_splash_screen_is_inside_visual_elements(self):
        visual_elements = self.manifest.find(".//uap:VisualElements", UAP_NS)
        self.assertIsNotNone(visual_elements)
        self.assertIsNotNone(visual_elements.find("uap:SplashScreen", UAP_NS))

    def test_internet_client_capability_is_declared(self):
        capabilities = [item.attrib.get("Name") for item in self.manifest.findall(".//m:Capability", MANIFEST_NS)]
        self.assertIn("internetClient", capabilities)

    def test_proxy_client_pages_are_registered_in_project(self):
        compile_items = {
            item.attrib.get("Include") for item in self.project.findall(".//m:Compile", MSBUILD_NS)
        }
        page_items = {
            item.attrib.get("Include") for item in self.project.findall(".//m:Page", MSBUILD_NS)
        }
        for name in (
            "SettingsPage.xaml.cs",
            "PlayerPage.xaml.cs",
            "ChannelPage.xaml.cs",
            "HistoryPage.xaml.cs",
            "Models\\ServerSettings.cs",
            "Models\\VideoItem.cs",
            "Models\\ChannelItem.cs",
            "Models\\SearchPage.cs",
            "Models\\VideoInfo.cs",
            "Services\\YouTubeApiClient.cs",
            "Services\\VisualTree.cs",
            "Services\\HistoryStore.cs",
        ):
            self.assertIn(name, compile_items)
        for name in ("SettingsPage.xaml", "PlayerPage.xaml", "ChannelPage.xaml", "HistoryPage.xaml"):
            self.assertIn(name, page_items)

    def test_settings_account_has_status_and_server_cookie_path(self):
        xaml = (ROOT / "src/YouTubeClient/SettingsPage.xaml").read_text(encoding="utf-8")
        code = (ROOT / "src/YouTubeClient/SettingsPage.xaml.cs").read_text(encoding="utf-8")
        self.assertIn("~/.config/lumia-youtube/cookies.txt", xaml)
        self.assertNotIn("CookiesBox", xaml)
        self.assertNotIn("OnPasteCookiesClick", code)
        self.assertNotIn("Clipboard", code)

    def test_channel_page_handles_missing_subscriber_count(self):
        xaml = (ROOT / "src/YouTubeClient/ChannelPage.xaml").read_text(encoding="utf-8")
        code = (ROOT / "src/YouTubeClient/ChannelPage.xaml.cs").read_text(encoding="utf-8")
        self.assertIn('Text="Подписчики: н/д"', xaml)
        self.assertIn('"Подписчики: н/д"', code)
        self.assertIn("UpdateChannelFollowers", code)

    def test_solution_and_sources_do_not_use_webview(self):
        solution = (ROOT / "YouTubeClient.sln").read_text(encoding="utf-8")
        self.assertIn("Debug|ARM = Debug|ARM", solution)
        self.assertIn("Release|ARM = Release|ARM", solution)
        for path in (ROOT / "src").rglob("*"):
            if path.suffix in {".cs", ".xaml"}:
                self.assertNotIn("WebView", path.read_text(encoding="utf-8"), str(path))


if __name__ == "__main__":
    unittest.main()
