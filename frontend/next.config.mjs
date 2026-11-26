process.env.NEXT_TELEMETRY_DISABLED = "1";
const backend = process.env.SPORTADMIN_BACKEND || "http://127.0.0.1:8010";

export default {
  poweredByHeader: false,
  devIndicators: false,
  async rewrites() {
    return [{source: "/api/:path*", destination: backend + "/api/:path*"}];
  },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        {key:"X-Frame-Options",value:"DENY"},
        {key:"X-Content-Type-Options",value:"nosniff"},
        {key:"Referrer-Policy",value:"no-referrer"},
        {key:"Permissions-Policy",value:"camera=(), microphone=(), geolocation=()"},
      ],
    }];
  },
};
