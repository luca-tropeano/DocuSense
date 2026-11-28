/** @type {import('next').NextConfig} */
// Build statica per DocuSense Desktop: nessun server Node, API sullo stesso
// origin del backend locale e output pronto da servire con FastAPI.
const nextConfig = {
  output: "export",
  distDir: "out-desktop",
  reactStrictMode: true,
  images: { unoptimized: true },
  env: { NEXT_PUBLIC_API_URL: "" },
};

module.exports = nextConfig;
