// next-auth och dess leverantörer: sessionen är den testet satt (globalThis.__session).
export class CredentialsSignin extends Error {}
export default function NextAuth() {
  return {
    handlers: {},
    auth: async () => globalThis.__session ?? null,
    signIn: async () => undefined,
    signOut: async () => undefined
  };
}
