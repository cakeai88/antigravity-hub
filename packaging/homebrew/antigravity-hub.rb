cask "antigravity-hub" do
  arch arm: "arm64", intel: "x86_64"

  version "5.7.10"
  sha256 arm:   :no_check,
         intel: :no_check

  url "https://github.com/dunova/antigravity-hub/releases/download/v#{version}/Antigravity-Hub-v#{version}-macos-#{arch}.dmg"
  name "Antigravity Hub"
  desc "Zero-proxy multi-account manager and dual-window quota hub for Google Antigravity"
  homepage "https://github.com/dunova/antigravity-hub"

  depends_on macos: ">= :monterey"

  app "Antigravity Hub.app"

  zap trash: [
    "~/.antigravity_hub",
    "~/Library/LaunchAgents/com.dunova.antigravity-hub.daemon.plist",
    "~/Library/Logs/antigravity-hub.log",
  ]
end
