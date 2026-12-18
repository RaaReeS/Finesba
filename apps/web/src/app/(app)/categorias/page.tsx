import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { CategoryManager } from "@/components/catalog/category-manager";
import { Skeleton } from "@/components/ui/skeleton";
import { listCategories } from "@/lib/api/invoices";
import { canWriteActiveOrg } from "@/lib/api/me";

export const metadata: Metadata = { title: "Categorías" };

export default function CategoriesPage() {
  return (
    <div className="grid grid-cols-1 gap-6">
      <PageHeader
        title="Categorías"
        description="Clasifica tus facturas para encontrarlas y analizar tus gastos."
      />
      <Suspense fallback={<Skeleton className="h-96 w-full rounded-xl" />}>
        <Categories />
      </Suspense>
    </div>
  );
}

async function Categories() {
  const [categories, canWrite] = await Promise.all([listCategories(), canWriteActiveOrg()]);
  return <CategoryManager categories={categories} canWrite={canWrite} />;
}
