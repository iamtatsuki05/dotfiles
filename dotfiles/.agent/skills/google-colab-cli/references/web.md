# Web allocation and handoff

Use this path for an authorized personal Colab Web run or Web versus CLI comparison. A Web session consumes CU even during setup. Keep the CLI monitor from creating a second VM during the test. Let an existing job finish and recover its outputs before changing its runtime. If another person's session is active, leave it alone.

1. Confirm the CLI account with whoami, the session list and usage. Match the Web account using the profile menu in the live browser. Browser IDs and account indices can change. If a consent prompt appears, obtain any required approval before accepting. A 503 alone does not establish a missing consent.
2. In a separate, idle Colab workspace open **Runtime → Change runtime type** (ランタイム → ランタイムのタイプを変更). Select the requested accelerator, note whether high RAM was forced, save and connect. Do not run example cells or edit the user's notebooks. If you see “Too many sessions”, inspect **Manage sessions** and stop trying to add VMs. Do not disconnect other jobs or switch accounts to bypass limits.
3. Wait for the connection to settle. Check **Resources**, the runtime label and the **Terminal** output. A request for H100 can result in A100, and a G4 request can result in L4. Record both the request and the actual device. Use the actual device only within the authorized hardware and experiment constraints. For a strict comparison, release the unused test VM through the Web UI after verifying its identity.
4. For an approved, newly created, otherwise idle Web runtime, generate a fresh tag locally. Run the single printed marker command in that runtime's Terminal. Never run a marker copied from a public notebook.

```bash
# Local
ctl="$SKILL_DIR/scripts/colab-control"
job=$(mktemp -d)
"$ctl" "$job" init
```

```bash
# Web Terminal, followed by the marker command printed above
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
```

5. Return to the local shell and use the verified device. For example, an A100 80 GB workload can require 79000 MiB.

```bash
"$ctl" "$job" attach --gpu A100 --min-mib 79000
```

The helper requires **exactly one** assignment on the authenticated account, the requested device, a matching marker and no match in the normal CLI store. It uses the CLI's Python library to register that Web assignment in an isolated store. This is a version-sensitive integration, not an upstream attach command. It does not allocate a VM. Never copy tokens from the browser or edit the normal sessions file. If binding fails, inspect the managed Web session directly. A failed check after binding may still leave a billable VM. Do not call new to recover it.

6. Continue at **put** in SKILL.md, using the same directory through release. For an existing project runner, supply the same --config and -s values on every CLI operation and disable the runner's allocation step. Keep exactly one owner for teardown.

For a comparison, record the time, requested GPU, RAM profile, actual GPU and VRAM, status, CU rate and simultaneous assignments. Use the same account and start from comparable session counts. Report changes in conditions such as time, consent and active sessions. One Web success following one CLI error does not identify the cause. Personal Colab CLI 0.8.1 has no region switch.
