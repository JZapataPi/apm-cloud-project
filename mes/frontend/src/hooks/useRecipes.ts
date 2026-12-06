import { useQuery } from '@tanstack/react-query';
import { listRecipes } from '../api/endpoints';

/** The 3 SCADA recipes; small and rarely changing, shared by filters and forms. */
export function useRecipes() {
  return useQuery({
    queryKey: ['recipes', 'list'],
    queryFn: ({ signal }) => listRecipes(signal),
    staleTime: 5 * 60_000,
    select: (page) => page.items,
  });
}
