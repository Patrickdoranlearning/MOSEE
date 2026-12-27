export default function Loading() {
  return (
    <div role="status" aria-label="Loading stock" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 animate-pulse">
      <div className="h-5 w-20 rounded bg-gray-200 mb-4" />
      <div className="h-44 rounded-xl bg-white border border-gray-100 shadow-sm mb-6" />
      <div className="h-10 rounded bg-gray-200 mb-6" />
      <div className="h-72 rounded-xl bg-white border border-gray-100 shadow-sm" />
    </div>
  )
}
