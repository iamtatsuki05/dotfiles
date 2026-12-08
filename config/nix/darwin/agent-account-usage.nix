{
  lib,
  homeDirectory,
  profile,
  ...
}:

{
  # Exits immediately unless ~/.config/agent-account-usage/config.toml enables warm-up.
  launchd.user.agents.agent-account-usage = lib.mkIf (profile == "full") {
    serviceConfig = {
      ProgramArguments = [
        "/usr/bin/env"
        "python3"
        "${homeDirectory}/src/dotfiles/scripts/agent_account_usage.py"
        "tick"
      ];
      EnvironmentVariables = {
        HOME = homeDirectory;
        PATH = "${homeDirectory}/.local/share/mise/shims:${homeDirectory}/.local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin";
      };
      StartInterval = 900;
      RunAtLoad = true;
      StandardOutPath = "${homeDirectory}/Library/Logs/agent-account-usage.log";
      StandardErrorPath = "${homeDirectory}/Library/Logs/agent-account-usage.log";
    };
  };
}
