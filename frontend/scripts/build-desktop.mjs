/* Build statica per DocuSense Desktop, compatibile con Windows e Linux. */
import { spawnSync } from "node:child_process";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const nextBin = resolve(root, "node_modules/next/dist/bin/next");

const result = spawnSync(process.execPath, [nextBin, "build"], {
  cwd: root,
  env: {
    ...process.env,
    DOCUSENSE_DESKTOP_BUILD: "1",
    NEXT_PUBLIC_API_URL: "",
  },
  stdio: "inherit",
});

process.exit(result.status ?? 1);
