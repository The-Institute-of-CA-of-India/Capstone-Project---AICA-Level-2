import { z } from "zod";

const email = z.string().trim().toLowerCase().pipe(z.email("Enter a valid email address"));

export const loginSchema = z.object({
  email,
  password: z.string().min(1, "Enter your password"),
});

export const emailSchema = z.object({ email });

export const newPasswordSchema = z
  .object({
    password: z.string().min(10, "Use at least 10 characters").max(72, "Use at most 72 characters"),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] });

export const inviteSchema = z.object({
  email,
  full_name: z.string().trim().min(1, "Enter their name").max(80),
});

export const confirmSchema = z.object({
  token_hash: z.string().min(1),
  type: z.enum(["invite", "recovery"]),
});

export type FormState = { error?: string; message?: string };

export const firstError = (error: z.ZodError): FormState => ({ error: error.issues[0]?.message });
