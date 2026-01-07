import React, { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

export default function UploadHub() {
  const { projectId } = useParams();
  const [docClass, setDocClass] = useState("annual_report");
  const [file, setFile] = useState(null);

  const {
    data: docs,
    isLoading,
    refetch,
  } = useQuery({
    queryKey: ["documents", projectId],
    queryFn: async () => {
      const res = await api.get(`/projects/${projectId}/documents`);
      return res.data;
    },
  });

  const uploadMutation = useMutation({
    mutationFn: async () => {
      const form = new FormData();
      form.append("file", file);
      form.append("doc_class", docClass);
      const res = await api.post(`/projects/${projectId}/documents`, form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      return res.data;
    },
    onSuccess: async () => {
      setFile(null);
      await refetch();
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (docId) => {
      const res = await api.delete(`/documents/${docId}`);
      return res.data;
    },
    onSuccess: async () => {
      await refetch();
    },
  });

  const sufficiency = useMemo(() => {
    const count = docs?.length || 0;
    return {
      dcf: count > 0,
      comps: true,
      multiples: true,
    };
  }, [docs]);

  return (
    <div data-testid="upload-hub" className="max-w-5xl">
      <div>
        <h1 data-testid="upload-title" className="text-2xl font-semibold text-slate-900">
          Upload Hub
        </h1>
        <p data-testid="upload-subtitle" className="mt-2 text-base text-slate-600">
          Upload once. Documents are available to all modes. (Manual-first entry; AI may suggest ranges.)
        </p>
        <div
          data-testid="upload-system-rule"
          className="mt-3 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
        >
          AI extracts evidence; humans decide inputs.
        </div>
      </div>

      <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card data-testid="upload-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="upload-card-title">Add Document</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              <div>
                <div className="text-sm font-medium text-slate-700">Document Type</div>
                <Select value={docClass} onValueChange={setDocClass}>
                  <SelectTrigger data-testid="docclass-trigger" className="mt-2">
                    <SelectValue placeholder="Select" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem data-testid="docclass-annual" value="annual_report">
                      Annual Report
                    </SelectItem>
                    <SelectItem data-testid="docclass-presentation" value="investor_presentation">
                      Investor Presentation
                    </SelectItem>
                    <SelectItem data-testid="docclass-transcript" value="earnings_transcript">
                      Earnings Call Transcript
                    </SelectItem>
                    <SelectItem data-testid="docclass-peer" value="peer_list">
                      Peer List (optional)
                    </SelectItem>
                    <SelectItem data-testid="docclass-other" value="other">
                      Other
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div>
                <div className="text-sm font-medium text-slate-700">File</div>
                <Input
                  data-testid="upload-file-input"
                  type="file"
                  className="mt-2"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                />
              </div>

              <Button
                data-testid="upload-submit-button"
                className="rounded-full bg-[#1E3A8A] hover:bg-[#19357A]"
                onClick={() => uploadMutation.mutate()}
                disabled={!file || uploadMutation.isPending}
              >
                Upload
              </Button>

              <Alert data-testid="upload-note" className="border-slate-200 bg-slate-50">
                <AlertTitle>Manual-first MVP</AlertTitle>
                <AlertDescription>
                  This version stores your documents but does not auto-fill numbers. Use Historicals for inputs; AI suggestions help with ranges.
                </AlertDescription>
              </Alert>
            </div>
          </CardContent>
        </Card>

        <Card data-testid="sufficiency-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="sufficiency-title">Data Sufficiency</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3 text-sm">
              <div data-testid="sufficiency-dcf">DCF: {sufficiency.dcf ? "OK" : "Needs docs (optional)"}</div>
              <div data-testid="sufficiency-comps">Comps: OK (manual peer table)</div>
              <div data-testid="sufficiency-multiples">Multiples: OK (manual price + historicals)</div>
              <div className="text-xs text-slate-500">
                Gating is enforced at run time based on locked assumptions + required inputs.
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="mt-8">
        <Card data-testid="documents-card" className="e1-card rounded-2xl">
          <CardHeader>
            <CardTitle data-testid="documents-title">Documents</CardTitle>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <div data-testid="documents-loading" className="text-sm text-slate-600">
                Loading…
              </div>
            ) : docs?.length ? (
              <Table data-testid="documents-table">
                <TableHeader>
                  <TableRow>
                    <TableHead>Filename</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>Uploaded</TableHead>
                    <TableHead></TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {docs.map((d) => (
                    <TableRow key={d.id} data-testid={`document-row-${d.id}`}>
                      <TableCell data-testid={`document-filename-${d.id}`}>{d.filename}</TableCell>
                      <TableCell data-testid={`document-class-${d.id}`}>{d.doc_class}</TableCell>
                      <TableCell data-testid={`document-uploaded-${d.id}`}>{d.uploaded_at?.slice(0, 10)}</TableCell>
                      <TableCell>
                        <Button
                          data-testid={`document-delete-${d.id}`}
                          variant="secondary"
                          className="rounded-full"
                          onClick={() => deleteMutation.mutate(d.id)}
                        >
                          Delete
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : (
              <div data-testid="documents-empty" className="text-sm text-slate-600">
                No documents yet.
              </div>
            )}

            <div className="mt-4">
              <Button
                data-testid="documents-refresh-button"
                variant="ghost"
                className="text-slate-600"
                onClick={() => refetch()}
              >
                Refresh
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
