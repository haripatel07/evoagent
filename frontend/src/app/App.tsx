import { useEffect, useState } from "react";
import { Layout } from "../components/Layout";
import { parseHash, type Route } from "./router";
import { OverviewPage } from "../pages/OverviewPage";
import { RouterPage } from "../pages/RouterPage";
import { DemoPage } from "../pages/DemoPage";
import { ExperimentsPage } from "../pages/ExperimentsPage";
import { ExperimentDetailPage } from "../pages/ExperimentDetailPage";
import { CaseStudyPage } from "../pages/CaseStudyPage";
import { ResearchQuestionsPage } from "../pages/ResearchQuestionsPage";
import { ComparisonPage } from "../pages/ComparisonPage";
import { EvidencePage } from "../pages/EvidencePage";
import { SystemPage } from "../pages/SystemPage";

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

  let page;
  switch (route.name) {
    case "router":
      page = <RouterPage />;
      break;
    case "demo":
      page = <DemoPage />;
      break;
    case "overview":
      page = <OverviewPage />;
      break;
    case "experiments":
      page = <ExperimentsPage />;
      break;
    case "experiment":
      page = <ExperimentDetailPage id={route.id} />;
      break;
    case "case-study":
      page = <CaseStudyPage />;
      break;
    case "questions":
      page = <ResearchQuestionsPage />;
      break;
    case "compare":
      page = <ComparisonPage />;
      break;
    case "evidence":
      page = <EvidencePage />;
      break;
    case "system":
      page = <SystemPage />;
      break;
  }

  return <Layout current={route}>{page}</Layout>;
}
