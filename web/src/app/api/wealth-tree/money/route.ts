import { forSignedIn } from '@/lib/wealth-api'
import { getMyMoney } from '@/lib/wealth-tree-db'

export const GET = forSignedIn((_request, userId) => getMyMoney(userId))
