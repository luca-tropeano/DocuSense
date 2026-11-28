/* Build statica per DocuSense Desktop, compatibile con Windows e Linux. */
const { spawnSync } = require("node:child_process");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const nextBin = require.resolve("next/dist/bin/next");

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
