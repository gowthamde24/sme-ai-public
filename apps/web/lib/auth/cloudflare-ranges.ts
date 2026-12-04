import { BlockList, isIP } from "node:net";

/**
 * Cloudflare's published address ranges (https://www.cloudflare.com/ips-v4 and https://www.cloudflare.com/ips-v6, read 1 Dec 2026). Used only to ask "did Cloudflare connect to our host?" (lib/auth/signup-limit.ts, clientIp). A range
 * Cloudflare adds later and this list lacks makes those requests share Cloudflare's address in the hourly brakes (stricter), never lets a sender choose their own address. SERVER ONLY.
 */
const V4 = ["173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18", "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22"];
const V6 = ["2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32"];

const ranges = new BlockList();
for (const [list, family] of [[V4, "ipv4"], [V6, "ipv6"]] as const) {
  for (const range of list) {
    const [net, bits] = range.split("/");
    ranges.addSubnet(net, Number(bits), family);
  }
}

export const fromCloudflare = (ip: string): boolean => isIP(ip) !== 0 && ranges.check(ip, isIP(ip) === 6 ? "ipv6" : "ipv4");
