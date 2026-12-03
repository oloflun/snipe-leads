import { Installningsskal } from "@/components/crm/app/installningar/Installningsskal";
import { APPENS_BAS } from "@/lib/crm/adress";

/**
 * Inställningarnas skal (steg 5.1): undermenyn och sidhuvudet ritas här, inte av
 * sidan, så att de står kvar medan en sektion laddar (loading.tsx) och när den
 * faller (error.tsx), båda under [[...sektion]]. Skalet läser den öppna sektionen
 * ur adressen. Grinden för vilken sektion som får öppnas sitter i sidan.
 */
export default function InstallningarLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <Installningsskal bas={APPENS_BAS}>{children}</Installningsskal>;
}
