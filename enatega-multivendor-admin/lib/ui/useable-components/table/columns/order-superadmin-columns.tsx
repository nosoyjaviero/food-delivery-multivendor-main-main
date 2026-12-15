// Interface and Types
import {
  IDataTableProps,
  ITableExtends,
} from '@/lib/utils/interfaces/table.interface';

// Prime React
import { Column } from 'primereact/column';
import {
  DataTable,
  DataTableSelectionMultipleChangeEvent,
  DataTablePageEvent,
} from 'primereact/datatable';
import DataTableColumnSkeleton from '@/lib/ui/useable-components/custom-skeletons/datatable.column.skeleton';

import { useTranslations } from 'next-intl';
import { ProgressSpinner } from 'primereact/progressspinner';
import { useEffect } from 'react';
// @ts-ignore
import './table.css';

const Table = <T extends ITableExtends>({
  header,
  data,
  selectedData,
  setSelectedData,
  columns,
  filters,
  size = 'small',
  loading,
  isSelectable = false,
  moduleName = 'Restaurant-Orders',
  handleRowClick,
  rowsPerPage = 10,
  className,
  scrollable = true,
  scrollHeight = '420px',
  // Server-side pagination props
  totalRecords,
  onPageChange,
  currentPage = 1,
  minWidth,
  globalFilterFields,
  sortField,
  sortOrder,
  onSortChange,
}: IDataTableProps<T>) => {
  const handleSelectionChange = (
    e: DataTableSelectionMultipleChangeEvent<T[]>
  ) => {
    if (setSelectedData) {
      setSelectedData(e.value);
    }
  };

  // Hooks
  const t = useTranslations();

  // Handlers
  const handlePageChange = (event: DataTablePageEvent) => {
    if (onPageChange) {
      const page = Math.floor(event.first / event.rows) + 1;
      onPageChange(page, event.rows);
    }
  };

  const isServerPaginated = Boolean(onPageChange && totalRecords !== undefined);

  const rowClassName = (data: T) => {
    let className = '';
    switch (moduleName) {
      case 'Restaurant-Order':
        className = data?.orderStatus === 'ASSIGNED' ? 'row-assigned' : '';
        break;
      case 'SuperAdmin-Order':
        className = data?.orderStatus === 'ASSIGNED' ? 'row-assigned' : '';
        break;
      default:
        break;
    }
    return `${className} ${handleRowClick ? 'hover-clickable-row' : ''}`;
  };

  const paginationProps = isServerPaginated
    ? {
        lazy: true,
        first: (currentPage - 1) * rowsPerPage,
        totalRecords: totalRecords,
        onPage: handlePageChange,
      }
    : {};

  useEffect(() => {
    if (!loading && data?.length === 0 && currentPage > 1 && onPageChange) {
      onPageChange(1, rowsPerPage);
    }
  }, [loading, data, currentPage, onPageChange, rowsPerPage]);

  // Garantiza un _id único por fila incluso si viene vacío ("") o duplicado
  const seenIds = new Set<string>();
  const normalizedData = (data || []).map((item: any, idx: number) => {
    let baseId = String(item?._id || item?.id || item?.orderId || `row-${idx}`);
    if (seenIds.has(baseId)) {
      baseId = `${baseId}-${idx}`;
    }
    seenIds.add(baseId);
    return {
      ...item,
      _id: baseId,
    };
  });

  return (
    <div className="responsive-admin-table">
      <DataTable
        header={header}
        paginator
        rows={rowsPerPage}
        rowsPerPageOptions={[10, 15, 25, 50]}
        value={normalizedData}
        selectionAutoFocus={true}
        size={size}
        selection={isSelectable ? selectedData || [] : []}
        onSelectionChange={isSelectable ? handleSelectionChange : undefined}
        className={className}
        dataKey="_id"
        tableStyle={{
          minWidth: minWidth ? minWidth : '50rem',
          minHeight: 'auto',
          maxHeight: '480px',
        }}
        selectionMode={isSelectable ? 'checkbox' : null}
        filters={filters}
        globalFilterFields={globalFilterFields}
        scrollable={scrollable}
        scrollHeight={scrollHeight}
        removableSort
        sortField={sortField}
        sortOrder={sortOrder}
        onSort={
          onSortChange
            ? (event) =>
                onSortChange(String(event.sortField || ''), event.sortOrder)
            : undefined
        }
        paginatorClassName="gap-2 rounded-b-xl border border-gray-200 px-3 py-2 dark:border-dark-600"
        rowClassName={rowClassName}
        onRowClick={handleRowClick}
        emptyMessage={
          loading ? (
            <div className="flex justify-center items-center h-full">
              <ProgressSpinner
                style={{ width: '20px', height: '20px' }}
                strokeWidth="6"
                fill="transparent"
                animationDuration=".5s"
                className="text-black"
              />
            </div>
          ) : (
            t('No Data Available')
          )
        }
        {...paginationProps}
      >
        {isSelectable && (
          <Column
            key="selection-column"
            columnKey="selection-column"
            selectionMode="multiple"
            headerStyle={{ width: '3rem' }}
          />
        )}
        {columns.map((col, index) => {
          const colKey = `${col?.propertyName || 'col'}-${index}`;
          return (
            <Column
              key={colKey}
              columnKey={colKey}
              field={col?.propertyName}
              header={col?.headerName}
              className="dark:text-white"
              headerClassName="sticky top-0 z-10 bg-white dark:text-white dark:bg-dark-900"
              footerClassName="dark:text-white dark:bg-dark-900"
              sortable={!col?.propertyName?.includes('action')}
              hidden={col?.hidden}
              bodyClassName="selectable-column"
              body={loading ? <DataTableColumnSkeleton /> : col.body}
            />
          );
        })}
      </DataTable>
    </div>
  );
};

export default Table;
