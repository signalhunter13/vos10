import React, { useMemo } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "@/index.css";
import "@/App.css";

import Home from "@/pages/Home";
import ProjectSetup from "@/pages/ProjectSetup";
import UploadHub from "@/pages/UploadHub";
import Historicals from "@/pages/Historicals";
import ModeDCF from "@/pages/ModeDCF";
import ModeComps from "@/pages/ModeComps";
import ModeMultiples from "@/pages/ModeMultiples";
import ValuationSummary from "@/pages/ValuationSummary";
import LayoutShell from "@/components/LayoutShell";

export default function App() {
  const queryClient = useMemo(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            retry: 1,
            refetchOnWindowFocus: false,
          },
        },
      }),
    [],
  );

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Home />} />

          <Route path="/projects/:projectId" element={<LayoutShell /> সং>}>
            <Route index element={<Navigate to="setup" replace />} />
            <Route path="setup" element={<ProjectSetup />} />
            <Route path="upload" element={<UploadHub />} />
            <Route path="historicals" element={<Historicals />} />
            <Route path="dcf" element={<ModeDCF />} />
            <Route path="comps" element={<ModeComps />} />
            <Route path="multiples" element={<ModeMultiples />} />
            <Route path="summary" element={<ValuationSummary />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
