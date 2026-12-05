/**
 * @fileoverview WhatsApp tab se connection pakka karna, taaki extension reload ke baad F5 na dabana pade.
 * Sirf ping aur inject karta hai; koi send message kabhi dobara nahi bhejta.
 */

export interface ConnectPorts {
  /** Content script na ho toh throw karta hai */
  ping(tabId: number): Promise<unknown>;
  inject(tabId: number): Promise<unknown>;
}

export function createConnector(ports: ConnectPorts) {
  /** Ek tab par ek time par ek hi koshish, warna do injection ho sakte hain */
  const running = new Map<number, Promise<boolean>>();

  async function attempt(tabId: number): Promise<boolean> {
    try {
      await ports.ping(tabId);
      return true;
    } catch {
      try {
        await ports.inject(tabId);
        await ports.ping(tabId);
        return true;
      } catch {
        console.error("[wcr] could not reconnect to the WhatsApp tab");
        return false;
      }
    }
  }

  return (tabId: number): Promise<boolean> => {
    const current = running.get(tabId) ?? attempt(tabId).finally(() => running.delete(tabId));
    running.set(tabId, current);
    return current;
  };
}
