import LegacyApp from "./App";
import ErpApp from "./erp/App";
export default function ErpEntry() {
  return new URLSearchParams(window.location.search).has("legacy") ? (
    <LegacyApp />
  ) : (
    <ErpApp />
  );
}
