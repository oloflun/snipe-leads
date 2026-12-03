import { KvittonVy } from "@/components/crm/app/kvitton/KvittonVy";
import { KvittoGrindad } from "@/components/crm/app/kvitton/KvittoGrindad";

/** Kvitton › Kvitton (steg 5.13): periodens underlag, skanningen, uppladdningen, exporten och godkännandet. */
export default function Page() {
  return (
    <KvittoGrindad vy="underlag">
      <KvittonVy />
    </KvittoGrindad>
  );
}
