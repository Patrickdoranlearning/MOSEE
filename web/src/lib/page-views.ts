/** Pages opened since the app was last loaded, so "Back" knows if there is one to return to. */
let views = 0

export function countPageView() {
  views += 1
}

export function hasPreviousPage() {
  return views > 1
}
