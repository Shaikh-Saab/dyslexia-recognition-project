import { networkInterfaces } from 'node:os'
import type { Plugin } from 'vite'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import qrcode from 'qrcode-terminal'

// Machines often expose several network adapters (real Wi-Fi/Ethernet,
// plus virtual ones from VMs, WSL, VPNs, etc). Only a real Wi-Fi/Ethernet
// adapter is reachable from a phone on the same home network, so prefer
// those and avoid picking a virtual adapter's IP by accident.
const VIRTUAL_ADAPTER_PATTERN = /virtualbox|vmware|hyper-v|wsl|vethernet|loopback|docker|tailscale|zerotier/i
const WIFI_ADAPTER_PATTERN = /wi-?fi|wireless|wlan/i

function pickBestNetworkUrl(urls: string[]): string | undefined {
  const ifaces = networkInterfaces()
  const ipToName = new Map<string, string>()
  for (const [name, addrs] of Object.entries(ifaces)) {
    for (const addr of addrs ?? []) {
      if (addr.family === 'IPv4') ipToName.set(addr.address, name)
    }
  }

  const scored = urls
    .map((url) => {
      const host = new URL(url).hostname
      const name = ipToName.get(host) ?? ''
      let score = 0
      if (WIFI_ADAPTER_PATTERN.test(name)) score += 2
      if (VIRTUAL_ADAPTER_PATTERN.test(name)) score -= 2
      return { url, name, score }
    })
    .sort((a, b) => b.score - a.score)

  return scored[0]?.url
}

// Prints an ASCII QR code for the best-guess LAN URL once the dev server
// starts, so the app can be opened on a phone by scanning it (requires --host).
function printNetworkQrCode(): Plugin {
  return {
    name: 'print-network-qr-code',
    configureServer(server) {
      server.httpServer?.once('listening', () => {
        const networkUrls = server.resolvedUrls?.network ?? []
        const bestUrl = pickBestNetworkUrl(networkUrls)
        if (!bestUrl) return
        qrcode.generate(bestUrl, { small: true }, (qr) => {
          console.log(`\nScan to open on your phone (same Wi-Fi): ${bestUrl}\n${qr}`)
          if (networkUrls.length > 1) {
            console.log(
              `If that doesn't work, try one of the other network URLs printed above instead.\n`,
            )
          }
        })
      })
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss(), printNetworkQrCode()],
  server: {
    host: true,
  },
})
