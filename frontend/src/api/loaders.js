import api from '../lib/axios';

export function productsLoader({ request }) {
  if (!localStorage.getItem('access_token')) {
    return { products: Promise.resolve([]), categories: Promise.resolve([]) };
  }
  const url = new URL(request.url);
  const params = {};
  const search = url.searchParams.get('search');
  const category = url.searchParams.get('category');
  const page = url.searchParams.get('page');
  if (search) params.search = search;
  if (category) params.category = category;
  if (page) params.page = page;
  return {
    products: api.get('/products/', { params }).then(r => r.data),
    categories: api.get('/categories/').then(r => r.data),
  };
}
