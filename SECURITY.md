# Security

For sensitive reports, use the repository's [private security advisory form](https://github.com/deepslit/flowmusic-cli/security/advisories/new). Please include the release, operating system and the smallest reproduction using synthetic data. Keep credentials, account identifiers, private links and recordings out of public issues.

## Local data

- Login opens a dedicated Chrome profile. Session material is stored in local files under `FLOWMUSIC_HOME`. The default is `%LOCALAPPDATA%\flowmusic-cli` on Windows and `~/.local/share/flowmusic-cli` elsewhere. Keep that directory separate from shared media and source checkouts.
- Use a separate profile for each account. Local logout removes the session file and preserves operation history and the local audio library.
- Use a dedicated media root for MCP. Review manifests and paths before running them. Keep HTTP transport on loopback and keep its bearer token private.
- A review package contains playable audio, cue labels and timing information. Check the mix for recorded speech before sharing. Disabling remix permission does not revoke existing media links.
- Keep FFmpeg updated and review untrusted media before processing it. Report reproducible problems with a synthetic sample wherever possible.
