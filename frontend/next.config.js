/** @type {import('next').NextConfig} */
/* eslint-disable @typescript-eslint/no-require-imports -- config Next.js in CommonJS */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
};

// La build desktop usa configurazione statica e API same-origin.
module.exports =
  process.env.DOCUSENSE_DESKTOP_BUILD === "1"
    ? require("./next.config.desktop.js")
    : nextConfig;
