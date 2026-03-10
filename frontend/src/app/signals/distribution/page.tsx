"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Users,
  Plus,
  Trash,
  PencilSimple,
  WhatsappLogo,
  PaperPlaneTilt,
  CircleNotch,
  Eye,
  X,
  CheckCircle,
  XCircle,
  ArrowLeft,
} from "@phosphor-icons/react";
import { AuthenticatedLayout } from "@/components/AuthenticatedLayout";
import { signalDistributionApi } from "@/lib/api";
import type {
  SignalDistributionList,
  SignalDistributionMember,
} from "@/types/api";
import { cn } from "@/lib/utils";
import { toast } from "sonner";
import Link from "next/link";

export default function DistributionPage() {
  const queryClient = useQueryClient();
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedList, setSelectedList] = useState<string | null>(null);
  const [showAddMember, setShowAddMember] = useState(false);

  // Form state
  const [listName, setListName] = useState("");
  const [listDesc, setListDesc] = useState("");
  const [memberName, setMemberName] = useState("");
  const [memberPhone, setMemberPhone] = useState("");
  const [memberEmail, setMemberEmail] = useState("");

  const { data: listsData, isLoading } = useQuery({
    queryKey: ["distribution-lists"],
    queryFn: signalDistributionApi.getLists,
  });

  const { data: listDetail } = useQuery({
    queryKey: ["distribution-list", selectedList],
    queryFn: () => signalDistributionApi.getList(selectedList!),
    enabled: !!selectedList,
  });

  const createMut = useMutation({
    mutationFn: () => signalDistributionApi.createList({ name: listName, description: listDesc || undefined }),
    onSuccess: () => {
      toast.success("Broadcast list created");
      setShowCreateModal(false);
      setListName("");
      setListDesc("");
      queryClient.invalidateQueries({ queryKey: ["distribution-lists"] });
    },
    onError: () => toast.error("Failed to create list"),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => signalDistributionApi.deleteList(id),
    onSuccess: () => {
      toast.success("List deleted");
      setSelectedList(null);
      queryClient.invalidateQueries({ queryKey: ["distribution-lists"] });
    },
    onError: () => toast.error("Failed to delete list"),
  });

  const addMemberMut = useMutation({
    mutationFn: () =>
      signalDistributionApi.addMember(selectedList!, {
        name: memberName,
        whatsapp_number: memberPhone,
        email: memberEmail || undefined,
      }),
    onSuccess: () => {
      toast.success("Member added");
      setShowAddMember(false);
      setMemberName("");
      setMemberPhone("");
      setMemberEmail("");
      queryClient.invalidateQueries({ queryKey: ["distribution-list", selectedList] });
      queryClient.invalidateQueries({ queryKey: ["distribution-lists"] });
    },
    onError: (err: { response?: { data?: { detail?: string } } }) => {
      toast.error(err?.response?.data?.detail || "Failed to add member");
    },
  });

  const removeMemberMut = useMutation({
    mutationFn: (memberId: string) => signalDistributionApi.removeMember(selectedList!, memberId),
    onSuccess: () => {
      toast.success("Member removed");
      queryClient.invalidateQueries({ queryKey: ["distribution-list", selectedList] });
      queryClient.invalidateQueries({ queryKey: ["distribution-lists"] });
    },
    onError: () => toast.error("Failed to remove member"),
  });

  if (isLoading) {
    return (
      <AuthenticatedLayout titleKey="signals.title">
        <div className="flex items-center justify-center py-20">
          <CircleNotch size={32} weight="bold" className="animate-spin text-primary" />
        </div>
      </AuthenticatedLayout>
    );
  }

  const lists = listsData?.lists || [];

  return (
    <AuthenticatedLayout titleKey="signals.title">
      <div className="max-w-5xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <Link href="/signals/" className="p-2 hover:bg-muted/50 rounded-xl transition-colors">
              <ArrowLeft size={20} />
            </Link>
            <div className="p-3 bg-green-500/10 rounded-2xl">
              <WhatsappLogo size={28} weight="fill" className="text-green-500" />
            </div>
            <div>
              <h1 className="text-2xl font-heading font-bold">Trade Broadcast</h1>
              <p className="text-sm text-muted-foreground">
                Manage WhatsApp recipients for trade signal broadcasts
              </p>
            </div>
          </div>
          <button
            onClick={() => setShowCreateModal(true)}
            className="btn-accent flex items-center gap-2"
          >
            <Plus size={16} weight="bold" />
            New List
          </button>
        </div>

        <div className="grid md:grid-cols-3 gap-6">
          {/* Lists Panel */}
          <div className="md:col-span-1 space-y-3 stagger-in">
            {lists.length === 0 ? (
              <div className="glass-card rounded-2xl p-8 text-center">
                <Users size={40} weight="light" className="text-muted-foreground mx-auto mb-3" />
                <p className="text-muted-foreground text-sm">No broadcast lists yet</p>
                <p className="text-xs text-muted-foreground mt-1">Create one to start broadcasting signals</p>
              </div>
            ) : (
              lists.map((list: SignalDistributionList) => (
                <button
                  key={list.id}
                  onClick={() => setSelectedList(list.id)}
                  className={cn(
                    "w-full text-left glass-card rounded-xl p-4 transition-colors",
                    selectedList === list.id ? "ring-2 ring-primary" : "glass-card-hover"
                  )}
                >
                  <div className="flex items-center justify-between">
                    <h3 className="font-semibold text-sm">{list.name}</h3>
                    <span className="glass-badge-muted">
                      {list.member_count} {list.member_count === 1 ? "member" : "members"}
                    </span>
                  </div>
                  {list.description && (
                    <p className="text-xs text-muted-foreground mt-1 line-clamp-2">{list.description}</p>
                  )}
                </button>
              ))
            )}
          </div>

          {/* Detail Panel */}
          <div className="md:col-span-2">
            {!selectedList ? (
              <div className="glass-card rounded-2xl p-12 text-center">
                <Eye size={40} weight="light" className="text-muted-foreground mx-auto mb-3" />
                <p className="text-muted-foreground">Select a list to view members</p>
              </div>
            ) : (
              <div className="glass-card rounded-2xl p-6">
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-lg font-heading font-bold">{listDetail?.name || "Loading..."}</h2>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => setShowAddMember(true)}
                      className="btn-accent flex items-center gap-1 !px-3 !py-1.5 !text-sm"
                    >
                      <Plus size={14} weight="bold" />
                      Add Member
                    </button>
                    <button
                      onClick={() => {
                        if (confirm("Delete this list and all its members?")) {
                          deleteMut.mutate(selectedList);
                        }
                      }}
                      className="p-2 text-red-500 hover:bg-red-500/10 rounded-lg"
                    >
                      <Trash size={16} />
                    </button>
                  </div>
                </div>

                {listDetail?.description && (
                  <p className="text-sm text-muted-foreground mb-4">{listDetail.description}</p>
                )}

                {/* Members Table */}
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b">
                        <th className="text-left py-2 font-medium">Name</th>
                        <th className="text-left py-2 font-medium">WhatsApp</th>
                        <th className="text-left py-2 font-medium">Email</th>
                        <th className="text-center py-2 font-medium">Broker</th>
                        <th className="text-right py-2 font-medium">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(listDetail?.members || []).length === 0 ? (
                        <tr>
                          <td colSpan={5} className="py-6 text-center text-muted-foreground">
                            No members yet. Add someone to get started.
                          </td>
                        </tr>
                      ) : (
                        (listDetail?.members || []).map((m: SignalDistributionMember) => (
                          <tr key={m.id} className="glass-table-row border-b last:border-0">
                            <td className="py-3 font-medium">{m.name}</td>
                            <td className="py-3">
                              <span className="flex items-center gap-1">
                                <WhatsappLogo size={14} className="text-green-500" />
                                {m.whatsapp_number}
                              </span>
                            </td>
                            <td className="py-3 text-muted-foreground">{m.email || "—"}</td>
                            <td className="py-3 text-center">
                              {m.snaptrade_connected ? (
                                <CheckCircle size={16} weight="fill" className="text-green-500 mx-auto" />
                              ) : (
                                <XCircle size={16} weight="fill" className="text-muted-foreground mx-auto" />
                              )}
                            </td>
                            <td className="py-3 text-right">
                              <button
                                onClick={() => removeMemberMut.mutate(m.id)}
                                className="p-1 text-red-500 hover:bg-red-500/10 rounded"
                              >
                                <Trash size={14} />
                              </button>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Create List Modal */}
        {showCreateModal && (
          <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50">
            <div className="glass-card rounded-2xl p-6 w-full max-w-md mx-4">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-heading font-bold">New Broadcast List</h3>
                <button onClick={() => setShowCreateModal(false)} className="p-1 hover:bg-muted/50 rounded-lg">
                  <X size={18} />
                </button>
              </div>
              <div className="space-y-4">
                <div>
                  <label className="text-sm font-medium mb-1 block">Name</label>
                  <input
                    type="text"
                    value={listName}
                    onChange={(e) => setListName(e.target.value)}
                    placeholder="e.g. Family Investors"
                    className="glass-input w-full px-3 py-2"
                  />
                </div>
                <div>
                  <label className="text-sm font-medium mb-1 block">Description (optional)</label>
                  <textarea
                    value={listDesc}
                    onChange={(e) => setListDesc(e.target.value)}
                    placeholder="Brief description of this list"
                    className="glass-input w-full px-3 py-2"
                    rows={2}
                  />
                </div>
                <button
                  onClick={() => createMut.mutate()}
                  disabled={!listName.trim() || createMut.isPending}
                  className="btn-accent w-full disabled:opacity-50"
                >
                  {createMut.isPending ? "Creating..." : "Create List"}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Add Member Modal */}
        {showAddMember && (
          <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50">
            <div className="glass-card rounded-2xl p-6 w-full max-w-md mx-4">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-heading font-bold">Add Member</h3>
                <button onClick={() => setShowAddMember(false)} className="p-1 hover:bg-muted/50 rounded-lg">
                  <X size={18} />
                </button>
              </div>
              <div className="space-y-4">
                <div>
                  <label className="text-sm font-medium mb-1 block">Name</label>
                  <input
                    type="text"
                    value={memberName}
                    onChange={(e) => setMemberName(e.target.value)}
                    placeholder="John Doe"
                    className="glass-input w-full px-3 py-2"
                  />
                </div>
                <div>
                  <label className="text-sm font-medium mb-1 block">WhatsApp Number</label>
                  <input
                    type="tel"
                    value={memberPhone}
                    onChange={(e) => setMemberPhone(e.target.value)}
                    placeholder="+14155552671"
                    className="glass-input w-full px-3 py-2"
                  />
                  <p className="text-xs text-muted-foreground mt-1">
                    E.164 format: + followed by country code and number
                  </p>
                </div>
                <div>
                  <label className="text-sm font-medium mb-1 block">Email (optional)</label>
                  <input
                    type="email"
                    value={memberEmail}
                    onChange={(e) => setMemberEmail(e.target.value)}
                    placeholder="john@example.com"
                    className="glass-input w-full px-3 py-2"
                  />
                </div>
                <button
                  onClick={() => addMemberMut.mutate()}
                  disabled={!memberName.trim() || !memberPhone.trim() || addMemberMut.isPending}
                  className="btn-accent w-full disabled:opacity-50"
                >
                  {addMemberMut.isPending ? "Adding..." : "Add Member"}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AuthenticatedLayout>
  );
}
