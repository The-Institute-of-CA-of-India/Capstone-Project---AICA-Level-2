import { useMemo, useState } from "react";
import { Link } from "@/lib/router-compat";
import { Bookmark, BookmarkCheck, BookOpen, MessageCircle, ThumbsUp } from "lucide-react";
import { CATEGORIES, categoryOfSpec } from "@/config";
import { useAuth } from "@/lib/auth";
import { getBookmarks, getExpert, getPosts, toggleBookmark, toggleHelpful } from "@/lib/storage";
import { useStoreVersion } from "@/lib/useStore";
import { timeAgo, formatINRShort, cn } from "@/lib/utils";
import { Avatar, DemoNote, EmptyState, PageHeader, VerifiedBadge } from "@/components/ct/misc";
import { Button } from "@/components/ct/button";
import type { Post } from "@/types";

export default function Feed() {
  const { user } = useAuth();
  useStoreVersion();
  const [filter, setFilter] = useState<string>("All");
  const [onlyBm, setOnlyBm] = useState(false);
  const bms = user ? getBookmarks(user.id) : [];
  const posts = getPosts();
  const shown = useMemo(
    () => posts.filter((p) => (filter === "All" || (getExpert(p.authorId)?.category ?? categoryOfSpec(p.tag)?.id) === filter) && (!onlyBm || bms.includes(p.id))),
    [posts, filter, onlyBm, bms],
  );

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <PageHeader eyebrow="Learn free" title="Knowledge Feed" sub="Short educational posts from experts across fields. Not professional advice." />
      <DemoNote>Demo data: all experts and posts are fictional.</DemoNote>

      <div className="scrollbar-none flex gap-2 overflow-x-auto pb-1" role="toolbar" aria-label="Filters">
        <button onClick={() => setOnlyBm(!onlyBm)} aria-pressed={onlyBm} className={cn("flex shrink-0 items-center gap-1 rounded-full border px-3 py-1.5 text-sm font-semibold", onlyBm ? "border-amber-400 bg-amber-300 text-emerald-950" : "border-amber-300 bg-white text-amber-700")}><Bookmark size={14} />Saved</button>
        {[{ id: "All", short: "All" }, ...CATEGORIES.filter((c) => posts.some((p) => (getExpert(p.authorId)?.category ?? categoryOfSpec(p.tag)?.id) === c.id))].map((c) => (
          <button key={c.id} onClick={() => setFilter(c.id)} aria-pressed={filter === c.id} className={cn("shrink-0 rounded-full border px-3 py-1.5 text-sm font-semibold", filter === c.id ? "border-emerald-800 bg-emerald-800 text-white" : "border-slate-200 bg-white text-slate-700")}>{c.short}</button>
        ))}
      </div>

      {shown.length === 0
        ? <EmptyState icon={<BookOpen className="text-emerald-300" size={36} />} title={onlyBm ? "No bookmarks yet" : "No posts for this filter"} hint="Try another field, or save posts to find them here." />
        : shown.map((p) => <PostCard key={p.id} post={p} />)}
    </div>
  );
}

function PostCard({ post }: { post: Post }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const author = getExpert(post.authorId);
  const helpful = user ? post.helpful.includes(user.id) : false;
  const bm = user ? getBookmarks(user.id).includes(post.id) : false;
  const long = post.body.length > 260;

  return (
    <article className="card p-4">
      <header className="flex items-center gap-3">
        <Avatar name={author?.name ?? "Expert"} online={author ? author.status === "Online" : undefined} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            {author ? <Link to={`/expert/${author.id}`} className="truncate font-semibold text-emerald-950 hover:underline">{author.name.replace(/\s*\(Demo\)/, "")}</Link> : <span className="font-semibold">Expert</span>}
            <VerifiedBadge />
          </div>
          <p className="text-xs text-slate-500">{author ? `${categoryOfSpec(post.tag)?.short ?? ""} · ` : ""}{timeAgo(post.createdAt)}</p>
        </div>
        <span className="chip-amber">{post.tag}</span>
      </header>
      <h2 className="mt-3 font-heading text-lg font-extrabold leading-snug text-emerald-950">{post.title}</h2>
      <p className={cn("mt-1 whitespace-pre-line text-sm leading-relaxed text-slate-ink", !open && long && "line-clamp-4")}>{post.body}</p>
      {long && <button onClick={() => setOpen(!open)} className="mt-1 text-sm font-semibold text-emerald-700">{open ? "Show less" : "Read more"}</button>}
      <footer className="mt-3 flex flex-wrap items-center gap-2 border-t pt-3">
        <Button size="sm" variant={helpful ? "default" : "outline"} aria-pressed={helpful} onClick={() => user && toggleHelpful(post.id, user.id)}><ThumbsUp size={14} />Helpful · {post.helpful.length}</Button>
        <Button size="sm" variant="ghost" aria-pressed={bm} onClick={() => user && toggleBookmark(user.id, post.id)}>{bm ? <BookmarkCheck size={14} /> : <Bookmark size={14} />}{bm ? "Saved" : "Save"}</Button>
        {author && user?.role === "client" && (
          <Button size="sm" variant="chat" className="ml-auto" asChild><Link to={`/chat/${author.id}`}><MessageCircle size={14} />Ask author · {formatINRShort(author.rate)}/min</Link></Button>
        )}
      </footer>
    </article>
  );
}
