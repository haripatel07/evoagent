import { useEffect, useState } from "react";
import { Layout } from "../components/Layout";
import { parseHash, type Route } from "./router";
import { DemoPage } from "../pages/DemoPage";

function useHashRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));
  useEffect(() => {
    const onChange = () => {
      setRoute(parseHash(window.location.hash));
      window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export function App() {
  const route = useHashRoute();
  return (
    <Layout current={route}>
      <DemoPage />
    </Layout>
  );
}