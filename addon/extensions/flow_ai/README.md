# Flow Assistant 0.1.0

An AI helper for Flow Network. It builds circuits and fluid networks, runs them, checks them and repairs what is wrong. Use the chat inside
Blender, or let an AI app outside of Blender do the work.

## Install

1. Install Flow Network 0.19.0 or newer first. For programs on boards, install Flow Controller too.
2. In Blender, open Edit > Preferences > Add-ons, open the arrow menu at the top right, choose Install from Disk and pick `flow_ai-0.1.0.zip`.

## The chat in Blender

It needs an API key of your own Anthropic account, and use is billed there. A claude.ai subscription is something else and does not include it.

1. Turn on **Allow Online Access** in Preferences > System.
2. Make a key at https://platform.claude.com/settings/keys and paste it in the add-on's preferences. It is saved with Blender's preferences on this
   computer, never in a .blend file. The variable `ANTHROPIC_API_KEY` works too.
3. Click the message bubble at the bottom of the 3D view, and ask for something, such as *Build a light that turns on when I press a button*.

The chat takes a quarter of the screen while it is open. The arrow at its top closes it. Everything it builds can be undone with Ctrl+Z.

**Model** and **Care** in the preferences set how much it thinks and costs. If the model declines a request for safety reasons, a second model can
answer it, and this is on by default.

**What is sent:** your messages, and a description of the parts in the scene. They go to Anthropic. The preferences tell you which models keep them for 30 days.

## AI apps outside of Blender

These use their own account, so no API key is needed here. Blender has to be open.

**Claude Desktop**

1. In the add-on's preferences press **Connect Claude Desktop**. This turns on Allow AI Apps on This Computer and writes `flow-network.mcpb` to your
   Downloads folder.
2. Claude Desktop opens and asks to install *Flow Network in Blender*. Press Install.
   If nothing opens, double-click the file, or drag it into the Claude Desktop window, or in Claude Desktop go to Settings > Extensions >
   Advanced settings > Install Extension and choose it.
3. With Blender open, ask Claude to build something in Blender.

You do this once. There is no settings file to edit, and it keeps working after updates of Blender and of this add-on. The older way, an entry in
`claude_desktop_config.json`, is not recommended: on Windows, Claude Desktop can overwrite that file and remove the entry.

**Claude Code**

Turn on Allow AI Apps on This Computer, press **Copy Command for Claude Code** and paste it into a terminal. If you did this with version 0.1.0, do it again.

Other apps that speak the Model Context Protocol work as well, with the same command. Only programs on this computer can connect, and only those that can
read a password file in your own user folder (`.flow_network`). It is there only while the setting is on.

## Modules

The assistant can look through your modules, add one to the scene and, when you ask for it, save parts of the scene as a new one.

## Programs need your click

When the assistant puts a program on a board, a card shows you the code, and it runs only after you allow it. That is also true for outside apps.

## For developers

- The chat calls the API over plain HTTPS and not through Anthropic's Python package, because that needs compiled parts that differ between
  the Python versions of Blender.
- `mcp_bridge.py` follows the Model Context Protocol of [2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/changelog.md), and the older
  ones that begin with `initialize`. It passes requests on to Blender over a local connection.
- All tools use the public API of Flow Network, described in its `API.md`.
