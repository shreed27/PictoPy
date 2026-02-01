export interface APIResponse {
  data?: {
    [key: string]: any;
  };
  success: boolean;
  error?: string;
  message?: string;
}

/**
 * Pagination metadata returned by paginated endpoints.
 */
export interface PaginationMeta {
  page: number;
  page_size: number;
  total_count: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

/**
 * Response type for paginated image queries.
 */
export interface PaginatedImagesResponse {
  success: boolean;
  message?: string;
  data: any[];
  pagination: PaginationMeta;
}

/**
 * Parameters for paginated image requests.
 */
export interface PaginatedImagesParams {
  page?: number;
  page_size?: number;
  tagged?: boolean;
  folder_id?: string;
  favourite_only?: boolean;
}
