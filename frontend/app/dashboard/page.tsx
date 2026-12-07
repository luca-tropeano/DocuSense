"use client";

import DocumentAclDialog from "@/components/DocumentAclDialog";
import DocumentChatPanel from "@/components/DocumentChatPanel";
import DashboardStats from "./_components/DashboardStats";
import DocumentsTable from "./_components/DocumentsTable";
import UploadCard from "./_components/UploadCard";
import VersionsPanel from "./_components/VersionsPanel";
import { useDocuments } from "./_hooks/useDocuments";

export default function DashboardPage() {
  const dashboard = useDocuments();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900">
            La tua area di studio
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Organizza appunti e dispense per materia, ripassa e fai domande con citazioni ai tuoi materiali.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void dashboard.loadDocuments()}
          className="btn-ghost"
          disabled={dashboard.loading}
        >
          Aggiorna
        </button>
      </div>

      <DashboardStats documents={dashboard.documents} />

      <UploadCard
        focus={dashboard.focus}
        onFocusChange={dashboard.setFocus}
        projects={dashboard.projects}
        selectedProject={dashboard.selectedProject}
        onSelectedProjectChange={dashboard.setSelectedProject}
        newProjectName={dashboard.newProjectName}
        onNewProjectNameChange={dashboard.setNewProjectName}
        creatingProject={dashboard.creatingProject}
        onCreateProject={() => void dashboard.createProject()}
        uploading={dashboard.uploading}
        activeJob={dashboard.activeJob}
        uploadMessage={dashboard.uploadMessage}
        onCloseMessage={() => dashboard.setUploadMessage(null)}
        onFile={(file) => void dashboard.uploadFile(file)}
        inputRef={dashboard.inputRef}
      />

      <DocumentsTable
        documents={dashboard.documents}
        loading={dashboard.loading}
        loadError={dashboard.loadError}
        needsPolling={dashboard.needsPolling}
        busyId={dashboard.busyId}
        onAcknowledge={(doc) => void dashboard.acknowledge(doc)}
        onPreview={dashboard.setPreviewDoc}
        onRename={(doc) => void dashboard.rename(doc)}
        onVersions={(doc) => void dashboard.showVersions(doc)}
        onAcl={dashboard.setAclDoc}
        onDelete={(doc) => void dashboard.handleDelete(doc)}
        onUploadClick={() => dashboard.inputRef.current?.click()}
      />

      {dashboard.versionsDoc && (
        <VersionsPanel
          document={dashboard.versionsDoc}
          versions={dashboard.versions}
          busyId={dashboard.busyId}
          onClose={() => dashboard.setVersionsDoc(null)}
          onRestore={(version) => void dashboard.restore(version)}
        />
      )}

      {dashboard.aclDoc && (
        <DocumentAclDialog
          document={dashboard.aclDoc}
          onClose={() => dashboard.setAclDoc(null)}
        />
      )}

      {dashboard.previewDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 sm:p-8">
          <div className="h-full max-h-[860px] w-full max-w-6xl">
            <DocumentChatPanel
              documentId={dashboard.previewDoc.id}
              onClose={() => dashboard.setPreviewDoc(null)}
            />
          </div>
        </div>
      )}
    </div>
  );
}
