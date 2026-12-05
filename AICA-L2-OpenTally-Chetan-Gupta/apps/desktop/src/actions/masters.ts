/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** Masters: groups, ledgers, stock items, godowns. Har action khuli company par store method call karta hai. */
import type { Nature, Unit } from "@opentally/core";
import type { CompanyHandle, CreateGroupInput, CreateLedgerInput, CreateStockItemInput } from "@opentally/store";
import { defineAction, type Session } from "./registry.js";
import { fields, optionalBoolean, optionalInteger, optionalText, text } from "./input.js";

function companyOf(session: Session): CompanyHandle {
  const handle = session.current();
  // requiresCompany registry me enforce hota hai; yeh sirf programmer error ke liye hai.
  if (handle === null) throw new Error("master action invoked without an open company");
  return handle;
}

export function masterActions() {
  return [
    defineAction<void, ReturnType<CompanyHandle["groups"]["list"]>>({
      name: "masters.groups.list",
      title: "List groups",
      requiresCompany: true,
      parse: () => undefined,
      run: (_input, session) => companyOf(session).groups.list(),
    }),
    defineAction<CreateGroupInput, ReturnType<CompanyHandle["groups"]["create"]>>({
      name: "masters.groups.create",
      title: "Create group",
      requiresCompany: true,
      parse(raw) {
        const input = fields(raw);
        const name = text(input, "name");
        // nature ki membership store check karta hai (group.nature), yahan sirf type.
        const nature = optionalText(input, "nature") as Nature | undefined;
        const parentId = optionalText(input, "parentId");
        return { name, ...(nature !== undefined ? { nature } : {}), ...(parentId !== undefined ? { parentId } : {}) };
      },
      run: (input, session) => companyOf(session).groups.create(input),
    }),

    defineAction<void, ReturnType<CompanyHandle["ledgers"]["list"]>>({
      name: "masters.ledgers.list",
      title: "List ledgers",
      requiresCompany: true,
      parse: () => undefined,
      run: (_input, session) => companyOf(session).ledgers.list(),
    }),
    defineAction<CreateLedgerInput, ReturnType<CompanyHandle["ledgers"]["create"]>>({
      name: "masters.ledgers.create",
      title: "Create ledger",
      requiresCompany: true,
      parse(raw) {
        const input = fields(raw);
        const name = text(input, "name");
        const groupId = text(input, "groupId");
        const opening = optionalInteger(input, "opening");
        const isBank = optionalBoolean(input, "isBank");
        const isCash = optionalBoolean(input, "isCash");
        const billWise = optionalBoolean(input, "billWise");
        const gstin = optionalText(input, "gstin");
        return {
          name,
          groupId,
          ...(opening !== undefined ? { opening } : {}),
          ...(isBank !== undefined ? { isBank } : {}),
          ...(isCash !== undefined ? { isCash } : {}),
          ...(billWise !== undefined ? { billWise } : {}),
          ...(gstin !== undefined ? { gstin } : {}),
        };
      },
      run: (input, session) => companyOf(session).ledgers.create(input),
    }),

    defineAction<void, ReturnType<CompanyHandle["items"]["list"]>>({
      name: "masters.items.list",
      title: "List stock items",
      requiresCompany: true,
      parse: () => undefined,
      run: (_input, session) => companyOf(session).items.list(),
    }),
    defineAction<CreateStockItemInput, ReturnType<CompanyHandle["items"]["create"]>>({
      name: "masters.items.create",
      title: "Create stock item",
      requiresCompany: true,
      parse(raw) {
        const input = fields(raw);
        const name = text(input, "name");
        // unit ki membership store check karta hai (item.unit), yahan sirf type.
        const unit = text(input, "unit") as Unit;
        const hsn = optionalText(input, "hsn");
        const gstRateBp = optionalInteger(input, "gstRateBp", 0, 10_000);
        const openingQty = optionalInteger(input, "openingQty", 0);
        const openingRate = optionalInteger(input, "openingRate", 0);
        return {
          name,
          unit,
          ...(hsn !== undefined ? { hsn } : {}),
          ...(gstRateBp !== undefined ? { gstRateBp } : {}),
          ...(openingQty !== undefined ? { openingQty } : {}),
          ...(openingRate !== undefined ? { openingRate } : {}),
        };
      },
      run: (input, session) => companyOf(session).items.create(input),
    }),

    defineAction<void, ReturnType<CompanyHandle["godowns"]["list"]>>({
      name: "masters.godowns.list",
      title: "List godowns",
      requiresCompany: true,
      parse: () => undefined,
      run: (_input, session) => companyOf(session).godowns.list(),
    }),
    defineAction<{ name: string }, ReturnType<CompanyHandle["godowns"]["create"]>>({
      name: "masters.godowns.create",
      title: "Create godown",
      requiresCompany: true,
      parse(raw) {
        return { name: text(fields(raw), "name") };
      },
      run: (input, session) => companyOf(session).godowns.create(input),
    }),
  ];
}
