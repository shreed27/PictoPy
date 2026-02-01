import { useCallback, useRef, useEffect } from 'react';
import { useInfiniteQuery } from '@tanstack/react-query';
import { fetchImagesPaginated } from '@/api/api-functions/images';
import { PaginatedImagesParams, PaginatedImagesResponse } from '@/types/API';
import { Image } from '@/types/Media';

const DEFAULT_PAGE_SIZE = 100;

interface UseInfiniteImagesOptions {
  /** Items per page (default: 100, max: 500) */
  pageSize?: number;
  /** Filter by tagged status */
  tagged?: boolean;
  /** Filter by folder ID */
  folderId?: string;
  /** Return only favourites */
  favouriteOnly?: boolean;
  /** Enable/disable the query */
  enabled?: boolean;
}

interface UseInfiniteImagesResult {
  /** Flattened array of all loaded images */
  images: Image[];
  /** Whether initial load is in progress */
  isLoading: boolean;
  /** Whether more pages are being fetched */
  isFetchingNextPage: boolean;
  /** Whether there are more pages to load */
  hasNextPage: boolean;
  /** Total count of images matching filters */
  totalCount: number;
  /** Fetch the next page of results */
  fetchNextPage: () => void;
  /** Refetch from the beginning */
  refetch: () => void;
  /** Error if any */
  error: Error | null;
  /** Current number of loaded pages */
  loadedPages: number;
}

/**
 * React hook for infinite scroll pagination of images.
 * 
 * Optimized for large image libraries (10k+ images).
 * Uses cursor-based pagination and automatic page caching.
 * 
 * @example
 * ```tsx
 * const { images, fetchNextPage, hasNextPage, isLoading } = useInfiniteImages({
 *   pageSize: 50,
 *   favouriteOnly: true,
 * });
 * 
 * // In your scroll handler or IntersectionObserver:
 * if (hasNextPage && !isFetchingNextPage) {
 *   fetchNextPage();
 * }
 * ```
 */
export function useInfiniteImages(
  options: UseInfiniteImagesOptions = {}
): UseInfiniteImagesResult {
  const {
    pageSize = DEFAULT_PAGE_SIZE,
    tagged,
    folderId,
    favouriteOnly = false,
    enabled = true,
  } = options;

  const queryKey = ['images', 'infinite', { pageSize, tagged, folderId, favouriteOnly }];

  const {
    data,
    fetchNextPage: fetchNext,
    hasNextPage: hasMore,
    isFetchingNextPage,
    isLoading,
    error,
    refetch,
  } = useInfiniteQuery({
    queryKey,
    queryFn: async ({ pageParam = 1 }) => {
      const params: PaginatedImagesParams = {
        page: pageParam,
        page_size: pageSize,
        tagged,
        folder_id: folderId,
        favourite_only: favouriteOnly,
      };
      return fetchImagesPaginated(params);
    },
    getNextPageParam: (lastPage: PaginatedImagesResponse) => {
      if (lastPage.pagination.has_next) {
        return lastPage.pagination.page + 1;
      }
      return undefined;
    },
    initialPageParam: 1,
    enabled,
    staleTime: 30000, // 30 seconds
    gcTime: 300000, // 5 minutes (formerly cacheTime)
  });

  // Flatten all pages into a single array
  const images: Image[] = data?.pages.flatMap((page: PaginatedImagesResponse) => page.data as Image[]) ?? [];
  
  // Get total count from the first page
  const totalCount = data?.pages[0]?.pagination.total_count ?? 0;
  
  // Number of loaded pages
  const loadedPages = data?.pages.length ?? 0;

  const fetchNextPage = useCallback(() => {
    if (hasMore && !isFetchingNextPage) {
      fetchNext();
    }
  }, [hasMore, isFetchingNextPage, fetchNext]);

  return {
    images,
    isLoading,
    isFetchingNextPage,
    hasNextPage: hasMore ?? false,
    totalCount,
    fetchNextPage,
    refetch,
    error: error as Error | null,
    loadedPages,
  };
}

/**
 * Hook to detect when user scrolls near the bottom of a container.
 * Use with useInfiniteImages for automatic infinite scroll.
 * 
 * @param callback - Function to call when bottom is reached
 * @param options - IntersectionObserver options
 * 
 * @example
 * ```tsx
 * const { images, fetchNextPage, hasNextPage } = useInfiniteImages();
 * const bottomRef = useInfiniteScrollTrigger(() => {
 *   if (hasNextPage) fetchNextPage();
 * });
 * 
 * return (
 *   <div>
 *     {images.map(img => <ImageCard key={img.id} image={img} />)}
 *     <div ref={bottomRef} /> {/* Invisible trigger element *\/}
 *   </div>
 * );
 * ```
 */
export function useInfiniteScrollTrigger(
  callback: () => void,
  options: { rootMargin?: string; threshold?: number } = {}
) {
  const { rootMargin = '200px', threshold = 0.1 } = options;
  const triggerRef = useRef<HTMLDivElement>(null);
  const callbackRef = useRef(callback);

  // Keep callback ref updated
  useEffect(() => {
    callbackRef.current = callback;
  }, [callback]);

  useEffect(() => {
    const element = triggerRef.current;
    if (!element) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const [entry] = entries;
        if (entry.isIntersecting) {
          callbackRef.current();
        }
      },
      { rootMargin, threshold }
    );

    observer.observe(element);

    return () => {
      observer.disconnect();
    };
  }, [rootMargin, threshold]);

  return triggerRef;
}

export default useInfiniteImages;
