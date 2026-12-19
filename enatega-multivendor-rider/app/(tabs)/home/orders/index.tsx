// Components
import HomeNewOrdersMain from "@/lib/ui/screen-components/home/orders/main/new-orders";
import TaxiDriverPanel from "@/lib/ui/screen-components/home/taxi";
import { useTaxiDriver } from "@/lib/context/global/taxi-driver.context";
import { useTranslation } from "react-i18next";

export default function HomeScreen() {
    // Hooks
    const {t} = useTranslation();
    const { isTaxiDriver } = useTaxiDriver();

  if (isTaxiDriver) {
    return <TaxiDriverPanel />;
  }

  return (
    <HomeNewOrdersMain route={{ key: "new_orders", title: t("New Orders") }} />
  );
}
