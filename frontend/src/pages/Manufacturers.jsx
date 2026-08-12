import { useEffect, useState, useRef } from 'react';
import { Upload, Plus, Search, Download, Trash2, RefreshCw, Package, Building, ChevronDown, ChevronUp } from 'lucide-react';
import toast from 'react-hot-toast';
import DataTable from '../components/ui/DataTable';
import Pagination from '../components/ui/Pagination';
import Modal from '../components/ui/Modal';
import EmptyState from '../components/ui/EmptyState';
import client from '../api/client';

export default function Manufacturers() {
  const [manufacturers, setManufacturers] = useState([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [keyword, setKeyword] = useState('');
  const [stats, setStats] = useState(null);

  const [uploadModal, setUploadModal] = useState(false);
  const [addModal, setAddModal] = useState(false);
  const [viewModal, setViewModal] = useState(false);
  const [editManufacturer, setEditManufacturer] = useState(null);
  const [viewManufacturer, setViewManufacturer] = useState(null);

  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef();

  const [form, setForm] = useState({
    name: '',
    address: '',
    contact_person: '',
    phone: '',
    mobile: '',
    email: '',
    website: '',
  });

  const [products, setProducts] = useState([]);
  const [productsLoading, setProductsLoading] = useState(false);
  const [productPage, setProductPage] = useState(1);
  const [productTotalPages, setProductTotalPages] = useState(1);
  const [productKeyword, setProductKeyword] = useState('');

  const [productForm, setProductForm] = useState({
    manufacturer_id: '',
    name: '',
    description: '',
    category: '',
    sku_code: '',
    unit: '',
    hsn_code: '',
    brand: '',
  });
  const [productModal, setProductModal] = useState(false);
  const [editProduct, setEditProduct] = useState(null);

  const loadManufacturers = async (p = page, kw = keyword) => {
    setLoading(true);
    try {
      const r = await client.get('/manufacturers', {
        params: { page: p, page_size: 50, keyword: kw || undefined },
      });
      setManufacturers(r.data.items);
      setTotal(r.data.total);
      setTotalPages(r.data.total_pages);
    } catch (e) {
      toast.error('Failed to load manufacturers');
    } finally {
      setLoading(false);
    }
  };

  const loadStats = async () => {
    try {
      const r = await client.get('/manufacturers/stats/summary');
      setStats(r.data);
    } catch {}
  };

  useEffect(() => {
    loadManufacturers();
    loadStats();
  }, []);

  useEffect(() => {
    loadManufacturers(page, keyword);
  }, [page, keyword]);

  const handleSearch = (e) => {
    e.preventDefault();
    setPage(1);
    loadManufacturers(1, keyword);
  };

  const handleUpload = async (files) => {
    if (!files?.length) return;
    setUploading(true);
    setUploadProgress(10);
    const fd = new FormData();
    Array.from(files).forEach(f => fd.append('files', f));
    try {
      setUploadProgress(40);
      const r = await client.post('/manufacturers/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: e => setUploadProgress(Math.round(10 + (e.loaded / e.total) * 50)),
      });
      setUploadProgress(100);
      toast.success(`Imported ${r.data.created} manufacturers, ${r.data.updated} updated`);
      setUploadModal(false);
      loadManufacturers(1, '');
      loadStats();
    } catch (e) {
      toast.error(e.message || 'Upload failed');
    } finally {
      setUploading(false);
      setTimeout(() => setUploadProgress(0), 1000);
    }
  };

  const handleSaveManufacturer = async () => {
    if (!form.name.trim()) { toast.error('Name is required'); return; }
    try {
      if (editManufacturer) {
        await client.put(`/manufacturers/${editManufacturer.id}`, form);
        toast.success('Manufacturer updated');
      } else {
        await client.post('/manufacturers', form);
        toast.success('Manufacturer added');
      }
      setAddModal(false);
      setEditManufacturer(null);
      setForm({ name: '', address: '', contact_person: '', phone: '', mobile: '', email: '', website: '' });
      loadManufacturers(1, '');
      loadStats();
    } catch (e) {
      toast.error(e.message || 'Failed to save');
    }
  };

  const handleDeleteManufacturer = async (id) => {
    if (!window.confirm('Delete this manufacturer and all its products?')) return;
    try {
      await client.delete(`/manufacturers/${id}`);
      toast.success('Manufacturer deleted');
      loadManufacturers(page, keyword);
      loadStats();
    } catch { toast.error('Failed to delete'); }
  };

  const openEditManufacturer = (m) => {
    setEditManufacturer(m);
    setForm({
      name: m.name,
      address: m.address || '',
      contact_person: m.contact_person || '',
      phone: m.phone || '',
      mobile: m.mobile || '',
      email: m.email || '',
      website: m.website || '',
    });
    setAddModal(true);
  };

  const openViewManufacturer = async (m) => {
    setViewManufacturer(m);
    setProducts([]);
    setProductPage(1);
    setProductKeyword('');
    await loadProducts(m.id);
    setViewModal(true);
  };

  const loadProducts = async (manufacturerId, p = productPage, kw = productKeyword) => {
    setProductsLoading(true);
    try {
      const r = await client.get(`/manufacturers/${manufacturerId}/products`, {
        params: { page: p, page_size: 20, keyword: kw || undefined },
      });
      setProducts(r.data.items);
      setProductTotalPages(r.data.total_pages);
    } catch { toast.error('Failed to load products'); }
    finally { setProductsLoading(false); }
  };

  useEffect(() => {
    if (viewManufacturer) {
      loadProducts(viewManufacturer.id, productPage, productKeyword);
    }
  }, [viewManufacturer, productPage, productKeyword]);

  const handleProductSearch = (e) => {
    e.preventDefault();
    setProductPage(1);
    loadProducts(viewManufacturer.id, 1, productKeyword);
  };

  const handleSaveProduct = async () => {
    if (!productForm.name.trim()) { toast.error('Product name is required'); return; }
    if (!productForm.manufacturer_id) { toast.error('Manufacturer is required'); return; }
    try {
      if (editProduct) {
        await client.put(`/manufacturers/products/${editProduct.id}`, productForm);
        toast.success('Product updated');
      } else {
        await client.post(`/manufacturers/${productForm.manufacturer_id}/products`, productForm);
        toast.success('Product added');
      }
      setProductModal(false);
      setEditProduct(null);
      setProductForm({
        manufacturer_id: viewManufacturer?.id || '',
        name: '',
        description: '',
        category: '',
        sku_code: '',
        unit: '',
        hsn_code: '',
        brand: '',
      });
      loadProducts(viewManufacturer.id, productPage, productKeyword);
    } catch (e) {
      toast.error(e.message || 'Failed to save product');
    }
  };

  const handleDeleteProduct = async (id) => {
    if (!window.confirm('Delete this product?')) return;
    try {
      await client.delete(`/manufacturers/products/${id}`);
      toast.success('Product deleted');
      loadProducts(viewManufacturer.id, productPage, productKeyword);
    } catch { toast.error('Failed to delete'); }
  };

  const openEditProduct = (p) => {
    setEditProduct(p);
    setProductForm({
      manufacturer_id: p.manufacturer_id,
      name: p.name,
      description: p.description || '',
      category: p.category || '',
      sku_code: p.sku_code || '',
      unit: p.unit || '',
      hsn_code: p.hsn_code || '',
      brand: p.brand || '',
    });
    setProductModal(true);
  };

  const handleExport = () => {
    window.open('http://localhost:8000/api/manufacturers/export/csv', '_blank');
  };

  const manufacturerColumns = [
    { key: 'name', label: 'Company Name', sortable: true, render: (val, row) => (
      <div>
        <div className="font-medium text-sm">{val}</div>
        {row.contact_person && <div className="text-xs text-muted">{row.contact_person}</div>}
      </div>
    )},
    { key: 'address', label: 'Location', render: (val) => {
      const addr = val || '';
      const cityMatch = addr.match(/(?:Chennai|Bangalore|Mumbai|Delhi|Kolkata|Hyderabad|Pune|Ahmedabad|Gurgaon|Noida)/i);
      return <span className="text-sm text-secondary">{cityMatch ? cityMatch[0] : addr.slice(0, 30)}</span>;
    }},
    { key: 'product_count', label: 'Products', render: (val) => <span className="font-medium text-primary">{val || 0}</span> },
    { key: 'phone', label: 'Phone', render: (val) => <span className="text-xs text-muted">{val || '—'}</span> },
    { key: 'email', label: 'Email', render: (val) => <span className="text-xs text-muted">{val || '—'}</span> },
    { key: 'id', label: '', render: (_, row) => (
      <div className="flex gap-2">
        <button className="btn btn-ghost btn-sm" onClick={() => openViewManufacturer(row)}><Building size={14} /> View</button>
        <button className="btn btn-ghost btn-sm" onClick={() => openEditManufacturer(row)}>Edit</button>
        <button className="btn btn-danger btn-sm" onClick={() => handleDeleteManufacturer(row.id)}><Trash2 size={12} /></button>
      </div>
    )},
  ];

  return (
    <>
      <div className="page-header">
        <div>
          <h1 className="page-title">Manufacturers</h1>
          <p className="page-subtitle">
            {total.toLocaleString()} companies
            {stats && <span> · {stats.total_products} products</span>}
          </p>
        </div>
        <div className="page-actions">
          <button className="btn btn-secondary btn-sm" onClick={handleExport}>
            <Download size={14} /> Export
          </button>
          <button className="btn btn-secondary btn-sm" onClick={() => {
            setEditManufacturer(null);
            setForm({ name: '', address: '', contact_person: '', phone: '', mobile: '', email: '', website: '' });
            setAddModal(true);
          }}>
            <Plus size={14} /> Add Company
          </button>
          <button className="btn btn-primary" onClick={() => setUploadModal(true)}>
            <Upload size={14} /> Upload Excel/CSV
          </button>
        </div>
      </div>

      {/* Search & Filter */}
      <div className="card mb-4">
        <form className="filter-bar" onSubmit={handleSearch}>
          <div className="search-input-wrapper" style={{ flex: 1 }}>
            <Search size={14} className="search-icon" />
            <input
              className="form-input"
              placeholder="Search by name, contact, email, phone..."
              value={keyword}
              onChange={e => setKeyword(e.target.value)}
              id="manufacturer-search"
            />
          </div>
          <button type="submit" className="btn btn-secondary btn-sm">Search</button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setKeyword(''); loadManufacturers(1, ''); }}>Clear</button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => loadManufacturers(page, keyword)}>
            <RefreshCw size={12} />
          </button>
        </form>
      </div>

      {/* Manufacturers Table */}
      <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
        <DataTable
          columns={manufacturerColumns}
          data={manufacturers}
          loading={loading}
          emptyMessage="No manufacturers found. Upload a file or add manually."
          rowKey="id"
        />
        <Pagination page={page} totalPages={totalPages} total={total} pageSize={50} onPageChange={setPage} />
      </div>

      {/* Upload Modal */}
      <Modal isOpen={uploadModal} onClose={() => setUploadModal(false)} title="Upload Manufacturers & Products">
        <div
          className={`upload-zone ${dragOver ? 'drag-over' : ''}`}
          onDragOver={e => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={e => { e.preventDefault(); setDragOver(false); handleUpload(e.dataTransfer.files); }}
          onClick={() => fileRef.current?.click()}
        >
          <div className="upload-zone-icon"><Upload size={32} /></div>
          <div className="upload-zone-title">Drop Excel/CSV file here or click to browse</div>
          <div className="upload-zone-hint">Columns: Company Name, Address, Contact Person, Phone, Mobile, Email, Website, Product Name, Category, SKU, Unit, HSN, Brand</div>
          <input ref={fileRef} type="file" multiple accept=".xlsx,.xls,.csv" style={{ display: 'none' }}
            onChange={e => handleUpload(e.target.files)} />
        </div>
        {uploading && (
          <div style={{ marginTop: 16 }}>
            <div className="flex justify-between text-sm mb-2">
              <span>Uploading & processing...</span>
              <span>{uploadProgress}%</span>
            </div>
            <div className="progress-bar"><div className="progress-bar-fill" style={{ width: `${uploadProgress}%` }} /></div>
          </div>
        )}
      </Modal>

      {/* Add/Edit Manufacturer Modal */}
      <Modal
        isOpen={addModal}
        onClose={() => { setAddModal(false); setEditManufacturer(null); }}
        title={editManufacturer ? 'Edit Manufacturer' : 'Add Manufacturer'}
        footer={
          <>
            <button className="btn btn-ghost" onClick={() => { setAddModal(false); setEditManufacturer(null); }}>Cancel</button>
            <button className="btn btn-primary" onClick={handleSaveManufacturer}>{editManufacturer ? 'Update' : 'Add'}</button>
          </>
        }
      >
        <div className="grid-cols-2">
          <div className="form-group">
            <label className="form-label">Company Name *</label>
            <input className="form-input" type="text" value={form.name} onChange={e => setForm(fm => ({ ...fm, name: e.target.value }))} required />
          </div>
          <div className="form-group">
            <label className="form-label">Contact Person</label>
            <input className="form-input" type="text" value={form.contact_person} onChange={e => setForm(fm => ({ ...fm, contact_person: e.target.value }))} />
          </div>
          <div className="form-group">
            <label className="form-label">Phone</label>
            <input className="form-input" type="text" value={form.phone} onChange={e => setForm(fm => ({ ...fm, phone: e.target.value }))} />
          </div>
          <div className="form-group">
            <label className="form-label">Mobile</label>
            <input className="form-input" type="text" value={form.mobile} onChange={e => setForm(fm => ({ ...fm, mobile: e.target.value }))} />
          </div>
          <div className="form-group">
            <label className="form-label">Email</label>
            <input className="form-input" type="email" value={form.email} onChange={e => setForm(fm => ({ ...fm, email: e.target.value }))} />
          </div>
          <div className="form-group">
            <label className="form-label">Website</label>
            <input className="form-input" type="url" value={form.website} onChange={e => setForm(fm => ({ ...fm, website: e.target.value }))} />
          </div>
        </div>
        <div className="form-group">
          <label className="form-label">Address</label>
          <textarea className="form-input" value={form.address} onChange={e => setForm(fm => ({ ...fm, address: e.target.value }))} rows={3} />
        </div>
      </Modal>

      {/* View Manufacturer with Products Modal */}
      <Modal
        isOpen={viewModal}
        onClose={() => { setViewModal(false); setViewManufacturer(null); setProducts([]); }}
        title={viewManufacturer?.name}
        size="lg"
        footer={
          <>
            <button className="btn btn-secondary btn-sm" onClick={() => {
              setProductForm({ ...productForm, manufacturer_id: viewManufacturer?.id || '' });
              setEditProduct(null);
              setProductModal(true);
            }}>
              <Plus size={14} /> Add Product
            </button>
          </>
        }
      >
        {/* Company Info */}
        {viewManufacturer && (
          <div className="grid-cols-2 mb-4 pb-4 border-b">
            <div className="form-group"><label className="form-label text-xs">Contact</label><div className="text-sm">{viewManufacturer.contact_person || '—'}</div></div>
            <div className="form-group"><label className="form-label text-xs">Phone</label><div className="text-sm">{viewManufacturer.phone || '—'}</div></div>
            <div className="form-group"><label className="form-label text-xs">Mobile</label><div className="text-sm">{viewManufacturer.mobile || '—'}</div></div>
            <div className="form-group"><label className="form-label text-xs">Email</label><div className="text-sm">{viewManufacturer.email || '—'}</div></div>
            <div className="form-group"><label className="form-label text-xs">Website</label><div className="text-sm">{viewManufacturer.website || '—'}</div></div>
            <div className="form-group col-span-2"><label className="form-label text-xs">Address</label><div className="text-sm">{viewManufacturer.address || '—'}</div></div>
          </div>
        )}

        {/* Products Table */}
        <div>
          <div className="filter-bar mb-4" style={{ padding: '8px 0', background: 'transparent' }}>
            <form className="search-input-wrapper" style={{ flex: 1, maxWidth: 300 }} onSubmit={handleProductSearch}>
              <Search size={14} className="search-icon" />
              <input className="form-input" placeholder="Search products..." value={productKeyword} onChange={e => setProductKeyword(e.target.value)} />
            </form>
            <span className="text-sm text-muted">Total: {products.length} products</span>
          </div>

          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            <DataTable
              columns={[
                { key: 'name', label: 'Product Name', sortable: true },
                { key: 'category', label: 'Category', render: val => <span className="text-sm text-secondary">{val || '—'}</span> },
                { key: 'sku_code', label: 'SKU', render: val => <span className="text-xs text-muted">{val || '—'}</span> },
                { key: 'brand', label: 'Brand', render: val => <span className="text-xs text-muted">{val || '—'}</span> },
                { key: 'unit', label: 'Unit', render: val => <span className="text-xs">{val || '—'}</span> },
                { key: 'hsn_code', label: 'HSN', render: val => <span className="text-xs text-muted">{val || '—'}</span> },
                { key: 'id', label: '', render: (_, row) => (
                  <div className="flex gap-2">
                    <button className="btn btn-ghost btn-sm" onClick={() => openEditProduct(row)}>Edit</button>
                    <button className="btn btn-danger btn-sm" onClick={() => handleDeleteProduct(row.id)}><Trash2 size={12} /></button>
                  </div>
                )},
              ]}
              data={products}
              loading={productsLoading}
              emptyMessage="No products. Click 'Add Product' to add items."
            />
            <Pagination page={productPage} totalPages={productTotalPages} total={products.length} pageSize={20} onPageChange={setProductPage} />
          </div>
        </div>
      </Modal>

      {/* Add/Edit Product Modal */}
      <Modal
        isOpen={productModal}
        onClose={() => { setProductModal(false); setEditProduct(null); }}
        title={editProduct ? 'Edit Product' : 'Add Product'}
        footer={
          <>
            <button className="btn btn-ghost" onClick={() => { setProductModal(false); setEditProduct(null); }}>Cancel</button>
            <button className="btn btn-primary" onClick={handleSaveProduct}>{editProduct ? 'Update' : 'Add'}</button>
          </>
        }
      >
        <div className="grid-cols-2">
          {[
            { key: 'name', label: 'Product Name *', type: 'text' },
            { key: 'category', label: 'Category', type: 'text' },
            { key: 'sku_code', label: 'SKU Code', type: 'text' },
            { key: 'brand', label: 'Brand', type: 'text' },
            { key: 'unit', label: 'Unit', type: 'text' },
            { key: 'hsn_code', label: 'HSN Code', type: 'text' },
          ].map(f => (
            <div key={f.key} className="form-group">
              <label className="form-label">{f.label}</label>
              <input
                className="form-input"
                type={f.type}
                value={productForm[f.key]}
                onChange={e => setProductForm(fm => ({ ...fm, [f.key]: e.target.value }))}
              />
            </div>
          ))}
        </div>
        <div className="form-group">
          <label className="form-label">Description</label>
          <textarea className="form-input" value={productForm.description} onChange={e => setProductForm(fm => ({ ...fm, description: e.target.value }))} rows={3} />
        </div>
      </Modal>
    </>
  );
}